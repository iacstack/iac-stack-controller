"""Offline plugin entrypoint smoke. Only the fixture kubectl handles resource reads."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

KUBECTL = shutil.which("kubectl")
PLUGIN = Path(sys.argv[1]).resolve(strict=True)
assert KUBECTL and PLUGIN.name == "kubectl-iacstack"
with tempfile.TemporaryDirectory() as home:
    root = Path(home)
    (root / PLUGIN.name).symlink_to(PLUGIN)
    fake = root / "kubectl"
    fake.write_text("""#!/usr/bin/env python3
import sys, json, os
a=sys.argv[1:]
assert 'get' in a and not set(a)&{'patch','create','apply','delete'}
if a[0]=='-n':
    if a[3].startswith('iacstackreconcile'): sys.exit(0)
    assert a[1]=='team' and a[3]=='iacstacks.iacstack.io'
    print(json.dumps(dict(apiVersion='iacstack.io/v1beta1',kind='IaCStack',
        metadata=dict(namespace='team',name='unit',generation=1,uid='u',creationTimestamp='2026-01-01T00:00:00Z'))))
else:
    assert a[0]=='get'
    case=os.environ.get('DOCTOR_CASE','')
    if a[1]=='serviceaccount' and not case:
        print('Error from server (Forbidden): fixture',file=sys.stderr)
        sys.exit(1)
    ns=a[a.index('-n')+1] if '-n' in a else ''
    spec=dict(versions=[dict(name='v1alpha1',served=True)])
    if a[2].endswith('.iacstack.io'):
        spec=dict(versions=[dict(name='v1alpha1',served=True,storage=False),dict(name='v1beta1',served=True,storage=True)])
    if a[2]=='workflows.argoproj.io':
        if case in ('NotFound','Forbidden','Unavailable'):
            print('Error from server ('+case+')',file=sys.stderr)
            sys.exit(1)
        if case=='disabled': spec['versions'][0]['served']=False
        if case=='wrong': spec['versions'][0]['name']='v1beta1'
    if a[1]=='workflowtemplates.argoproj.io':
        spec=dict(serviceAccountName='iacstack-runner',entrypoint='main',
                  arguments=dict(parameters=[dict(name='intent')]),
                  templates=[dict(name='main',container=dict(image='fixture'))])
    print(json.dumps(dict(apiVersion='v1',kind='Fixture',metadata=dict(name=a[2],namespace=ns),
          spec=spec,status=dict(availableReplicas=1))))
""")
    fake.chmod(0o700)
    env = dict(PATH=home + os.pathsep + os.environ["PATH"], HOME=home, KUBECONFIG=home+"/none")

    def run(*args, exitcode=0):
        p = subprocess.run([KUBECTL, "iacstack", *args], env=env, capture_output=True, text=True)
        assert p.returncode == exitcode, (args, p.returncode, p.stderr, p.stdout)
        print("PASS", *args[:2], "exit", exitcode)
        return p.stdout

    assert "kubectl-iacstack" in run("version")
    for version in ["v1alpha1", "v1beta1"]:
        manifest = root / "intent.yaml"
        spec = {"sourceRef": {"repository": "fixture"}, "pipelineRef": {"name": "demo"},
                "inputs": {"n": 1, "enabled": True}}
        stack = dict(apiVersion="iacstack.io/"+version, kind="IaCStack", metadata={"name":"unit"}, spec=spec)
        manifest.write_text(json.dumps(stack))
        assert "SourceAndReferenceValid" in run("contract", "validate", str(manifest))
        spec["workflowRef"] = spec["pipelineRef"]
        manifest.write_text(json.dumps(stack))
        run("contract", "validate", str(manifest), exitcode=2)
        for ref in ("workflowRef", "pipelineRef"):
            for name, revision, code in [
                ("a.b-c", None, 0), ("a..b", "v1", 2), ("a.-b", "v1", 2), ("a-.b", "v1", 2),
                ("demo", "", 2), ("demo", "latest", 0), ("demo", "é"*256, 0), ("demo", "é"*257, 2)
            ]:
                source = {"repository": "fixture"}
                if revision is not None:
                    source["version"] = revision
                stack["spec"] = {ref: {"name": name}, "sourceRef": source}
                manifest.write_text(json.dumps(stack))
                run("contract", "validate", str(manifest), exitcode=code)
    assert "Identity" in run("describe","unit","-n","team")
    assert "EXECUTION_PHASE" in run("status","unit","-n","team","--legacy")
    assert " ".join(run("status","unit","-n","team").splitlines()[0].split()) == "NAME STATUS APPROVAL DRIFT NEXT ACTION AGE"
    assert json.loads(run("status","unit","-n","team","-o","json"))["name"]=="unit"
    rows = json.loads(run("doctor","-n","team","--workflow","demo","-o","json",exitcode=5))
    assert any(r["reason"]=="Forbidden" for r in rows)

    for case, status, reason in [
        ("ready", "PASS", "Observed"), ("NotFound", "FAIL", "NotFound"),
        ("Forbidden", "UNKNOWN", "Forbidden"), ("Unavailable", "UNKNOWN", "Unavailable"),
        ("wrong", "FAIL", "IncompatibleOrNotReady"), ("disabled", "FAIL", "IncompatibleOrNotReady")
    ]:
        env["DOCTOR_CASE"] = case
        rows = json.loads(run("doctor", "-n", "team", "--workflow", "demo", "-o", "json",
                              exitcode=0 if case == "ready" else 5))
        row, = [r for r in rows if r["check"] == "customresourcedefinition/workflows.argoproj.io"]
        assert (row["status"], row["reason"]) == (status, reason), row
        print("PASS Argo Workflow CRD", case, status, reason)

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
import sys, json
a=sys.argv[1:]
assert 'get' in a and not set(a)&{'patch','create','apply','delete'}
if a[0]=='-n':
    if a[3].startswith('iacstackreconcile'): sys.exit(0)
    assert a[1]=='team' and a[3]=='iacstacks.iacstack.io'
    print(json.dumps(dict(apiVersion='iacstack.io/v1beta1',kind='IaCStack',
        metadata=dict(namespace='team',name='unit',generation=1,uid='u',creationTimestamp='2026-01-01T00:00:00Z'))))
else:
    assert a[0]=='get'
    if a[1]=='serviceaccount':
        print('Error from server (Forbidden): fixture',file=sys.stderr)
        sys.exit(1)
    ns=a[a.index('-n')+1] if '-n' in a else ''
    print(json.dumps(dict(apiVersion='v1',kind='Fixture',metadata=dict(name=a[2],namespace=ns),
          spec=dict(versions=[dict(name='v1alpha1',served=True)]),status=dict(availableReplicas=1))))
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
    assert "Identity" in run("describe","unit","-n","team")
    assert run("status","unit","-n","team","--legacy") == run("status","unit","-n","team")
    assert json.loads(run("status","unit","-n","team","-o","json"))["name"]=="unit"
    rows = json.loads(run("doctor","-n","team","--workflow","demo","-o","json",exitcode=5))
    assert any(r["reason"]=="Forbidden" for r in rows)

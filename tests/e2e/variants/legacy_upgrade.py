"""Old client and two served API versions against a single storage version."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import yaml
import composition as c
import live as v
import lab as l
from rfc_kind import NS, command, get, k, run

VERSIONS = ["v1alpha1", "v1beta1"]


def read(path):
    return json.loads(k("get", "--raw", path).stdout)


def changes(url, rv):
    query = "?watch=true&timeoutSeconds=3&resourceVersion=" + rv
    return [json.loads(line) for line in k("get", "--raw", url + query).stdout.splitlines()]


def roundtrip():
    ns = "old-client"
    k("create", "namespace", ns)
    digest = "3" * 64
    ref = dict(name="inactive", uid="isolated", generation=1, revisionAnnotation="")
    active = dict(stackRef=ref, workflow="legacy", workflowUID="workflow", intentHash=digest)
    specs = {
        "approval": dict(stack="inactive", stackUID="isolated", workflowUID="workflow", nodeID="node",
                         planID=digest, decision="Reject"),
        "claim": dict(active, authorization="synthetic", grantID=digest),
        "retry-request": dict(active, sequence=1, attempt=1, origin="Spec", snapshotHash=digest, runRequestUID=""),
        "reconcile-request": dict(stackUID="isolated", sequence=1),
        "run-request": dict(stackRef=ref, runtimeOverrides=dict(test=[0, False, dict(typed="yes")])),
        "check-request": dict(stackRef=ref, operation="Check", intentHash=digest, alias=l.ENGINE,
                              integrationHash=digest),
        "iacstack": dict(sourceRef=dict(repository="https://example.org/legacy.git", path=".", version="latest"), lifecycle=dict(destroy=False, deletionPolicy="Retain"),
                         inputs=dict(flag=False, zero=0, nested=[dict(old=True)]), suspend=True),
    }
    for key, spec in specs.items():
        crd = yaml.safe_load(Path("config/crd", key + ".yaml").read_text())
        names = crd["spec"]["names"]
        paths = [f"/apis/iacstack.io/{version}/namespaces/{ns}/" + names["plural"] for version in VERSIONS]
        rv = [read(path)["metadata"]["resourceVersion"] for path in paths]
        saved = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            watchers = [pool.submit(changes, path, r) for path, r in zip(paths, rv)]
            for i, version in enumerate(VERSIONS):
                name = "from-" + version
                doc = dict(apiVersion="iacstack.io/" + version, kind=names["kind"],
                           metadata=dict(namespace=ns, name=name), spec=spec.copy())
                if key == "iacstack":
                    doc["spec"][["pipelineRef", "workflowRef"][i]] = dict(name=l.ENGINE)
                result = k("create", "--raw", paths[i], "-f", "-", data=json.dumps(doc))
                stored = json.loads(result.stdout)
                assert stored["spec"] == doc["spec"]
                saved[name] = stored["metadata"]["uid"], stored["spec"]
                if key == "iacstack":
                    doc["metadata"]["name"] = "invalid-" + version
                    doc["spec"][["workflowRef", "pipelineRef"][i]] = dict(name=l.ENGINE)
                    rejected = k("create", "--raw", paths[i], "-f", "-", data=json.dumps(doc), fail=False)
                    assert rejected.returncode and "mutually exclusive" in rejected.stderr
            for path, version, watch in zip(paths, VERSIONS, watchers):
                events = [e["object"] for e in watch.result() if e["type"] == "ADDED"]
                assert len(events) == 2
                for rows in (events, read(path)["items"], [read(path + "/" + n) for n in saved]):
                    assert len(rows) == 2
                    for o in rows:
                        assert o["apiVersion"] == "iacstack.io/" + version
                        assert (o["metadata"]["uid"], o["spec"]) == saved[o["metadata"]["name"]]
                print("PASS alpha-beta GET LIST WATCH", names["kind"], version,
                      *(s[0] for s in saved.values()))


def old_client(name):
    file = "kubectl-iacstack-v0.8.7-linux-amd64.zip"
    archive, plugin = l.D / file, l.D / "old-client" / "kubectl-iacstack"
    command("curl", "-fsSL", "--retry", "3", "-o", str(archive),
            "https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.7/" + file)
    checksum = sha256(archive.read_bytes()).hexdigest()
    assert checksum == "a9fbdc5ee6b344a733938b9fd062ac00128bf8efff920c8ac385821cebf31dbc"
    plugin.parent.mkdir()
    with ZipFile(archive) as z:
        plugin.write_bytes(z.read("kubectl-iacstack"))
    plugin.chmod(0o700)
    assert "0.8.7" in command(str(plugin), "version").stdout
    x = run(name)
    for args in ([], ["--legacy"]):
        listing = command(str(plugin), "status", name, "-n", NS, "-o", "json", *args).stdout
        assert x["workflowUID"] in json.dumps(json.loads(listing))
    assert run(name)["workflowUID"] == x["workflowUID"] and run(name)["sequence"] == 1
    print("PASS v0.8.7 default and legacy status", checksum, x["workflowUID"], x["intentHash"])


def downgrade(cfg):
    c.catalog(cfg)
    command("docker", "cp", str(l.D / "catalog-source" / "catalog"), c.NODE + ":" + c.ROOT)
    doc = c.generate("compat", "single")
    doc["spec"]["suspend"] = True
    c.create(doc)
    c.phase("compat", "Suspended")
    parent = get(c.PARENT, "compat")["metadata"]
    assert parent.get("finalizers") and len(c.members(parent["uid"])) == 1
    chart = "iacstack-controller"
    command("helm", "pull", "oci://ghcr.io/iacstack/charts/" + chart, "--version", v.VERSION,
            "--untar", "--destination", str(l.D))
    old = l.D / chart
    assert str(yaml.safe_load((old / "Chart.yaml").read_text())["version"]) == v.VERSION
    before = get("deployment", "candidate")["metadata"]["generation"]
    probe = command("helm", "upgrade", "candidate", str(old), "-n", NS, "--dry-run=server", "--reset-values",
                    "-f", "-", data=yaml.safe_dump(dict(cfg, image=dict(tag="v0.8.7", pullPolicy="Never"))), fail=False)
    assert get("deployment", "candidate")["metadata"]["generation"] == before
    assert get(c.PARENT, "compat")["metadata"]["uid"] == parent["uid"]
    print("downgrade dry-run only", parent["uid"], "helm exit", probe.returncode, "finalizers", len(parent["finalizers"]))
    if not probe.returncode:
        print("BLOCKED old chart dry-run permits incompatible profile")
        raise AssertionError("unprotected")
    assert "composition" in probe.stderr.lower()
    print("refusal mentions composition")


def exercise(cfg):
    name = "compose-legacy"
    l.new(name)
    first = l.done(name)
    ids = v.served_objects(name)
    assert len(ids) == 7
    print("storage v1alpha1", json.dumps(ids, sort_keys=True))
    results = [v.test_case(roundtrip), v.test_case(old_client, name), v.test_case(downgrade, cfg)]
    assert run(name)["workflowUID"] == first["workflowUID"]
    assert all(results)

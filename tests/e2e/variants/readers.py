"""Read current bindings after deleting the real review artifact and native owner."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os

import composition as c
import lab as l
import live as v
import parents
from rfc_kind import EXEC, NS, apply, cli, get, k, pending, status, wait


def governed(package, entry, row):
    if entry["name"] == "single":
        alias = "review-" + l.ENGINE
        package["stacks"][0]["spec"]["workflowRef"]["name"] = alias
        entry["workflows"].append(alias)


@contextmanager
def limited():
    config = json.loads(k("config", "view", "--minify", "--raw", "-o", "json").stdout)
    config["users"][0]["user"]["as"] = "system:serviceaccount:" + NS + ":receipts"
    path = l.D / "reader-config"
    previous = os.environ["KUBECONFIG"]
    try:
        with open(path, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            json.dump(config, f)
        os.environ["KUBECONFIG"] = str(path)
        yield
    finally:
        os.environ["KUBECONFIG"] = previous
        path.unlink(missing_ok=True)


def next_review(native):
    item, = [(node_id, artifact) for node_id, node in native["status"]["nodes"].items()
             if node.get("type") == "Pod" and node.get("templateName") == "plan"
             for artifact in node.get("outputs", {}).get("artifacts", [])
             if artifact["name"] == "plan-review-text"]
    return item


def remove_review(x, digest):
    workflow = x["workflow"]
    if v.ARGO:
        # The lab has a disposable local object store. Delete only the review for this workflow.
        native = get("workflow", workflow, EXEC)
        assert native["metadata"]["uid"] == x["workflowUID"]
        node_id, artifact = next_review(native)
        key = artifact["s3"]["key"]
        pod = workflow + "-plan-" + node_id.rsplit("-", 1)[-1]
        assert key == workflow + "/" + pod + "/plan.txt"
        assert artifact["s3"].get("bucket", "iacstack-artifacts") == "iacstack-artifacts"
        code = """
import boto3, hashlib, sys
store = boto3.client("s3", endpoint_url="http://127.0.0.1:9000", region_name="us-east-1",
                     aws_access_key_id="local", aws_secret_access_key="local")
target = dict(Bucket="iacstack-artifacts", Key=sys.argv[1])
assert hashlib.sha256(store.get_object(**target)["Body"].read()).hexdigest() == sys.argv[2]
store.delete_object(**target)
assert not store.list_objects_v2(Bucket=target["Bucket"], Prefix=target["Key"]).get("Contents")
"""
        k("-n", EXEC, "exec", "deployment/artifact-store", "--", "python", "-c", code, key,
          digest)
    else:
        secret = "review-" + workflow
        assert get("secret", secret, EXEC)["metadata"]["annotations"]["iacstack.io/run-uid"] == x["workflowUID"]
        k("-n", EXEC, "delete", "secret", secret)
        assert not k("-n", EXEC, "get", "secret", secret, "--ignore-not-found", "-o", "name").stdout
    print("PASS removed review", x["workflowUID"])


def exercise(cfg):
    v.features(cfg)
    commit = parents.configure(cfg, governed)
    name = "receipt-owner"
    c.create(c.generate(name, "single"))
    uid = get(c.PARENT, name)["metadata"]["uid"]
    phase = parents.actor(name, "WaitingForApproval", "Reviewer", "app")
    child = phase["children"][0]["name"]
    gate = pending(child)
    with v.b.review_access():
        raw = cli("plan", child)
        assert sha256(raw.encode()).hexdigest() == gate["approval"]["preview"]["sha256"]
        cli("approve", child, "--plan-id", gate["approval"]["planID"])
    x = l.done(child)
    assert c.phase(name, "Ready")["template"]["commit"] == commit
    assert "executionHistory" not in status(child)
    apply(l.obj("ServiceAccount", "receipts", NS, "v1"))
    l.grant(NS, "receipt-only", "receipts", [
        dict(apiGroups=["iacstack.io"], resources=["iacstackcompositions"], resourceNames=[name], verbs=["get"]),
        dict(apiGroups=["iacstack.io"], resources=["iacstacks"], resourceNames=[child], verbs=["get"]),
        dict(apiGroups=[""], resources=["configmaps"], resourceNames=["iacstack-capabilities"], verbs=["get"])],
        source=NS)

    def read():
        with limited():
            for namespace, resource in [(EXEC, v.b.native()), (NS, c.PARENT), (NS, "iacstack")]:
                deny = k("-n", namespace, "get", resource, fail=False)
                assert deny.returncode and "Forbidden" in deny.stderr
            parent = json.loads(cli("composition", "describe", name, "--uid", uid, "-o", "json"))
            assert parent["uid"] == uid
            row = status(child)["execution"]
            assert row["composition"]["uid"] == uid and row["composition"]["templateCommit"] == commit
            assert row["workflowUID"] == x["workflowUID"] and row["acceptedApproval"]["decision"] == "Approve"
            cli("composition", "describe", "not-visible", "-o", "json", reject=True)
            cli("history", child, "-o", "json", reject=True)
            cli("history", child, "--receipts", reject=True)
            row = {k: row[k] for k in ("composition", "sequence", "workflowUID", "acceptedApproval", "closure")}
            return sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()

    def native_history():
        history = json.loads(cli("history", child, "-o", "json"))
        assert history["stackUID"] == v.uid(child)
        return [(row["sequence"], row["uid"]) for row in history["items"]]

    assert native_history() == [(x["sequence"], x["workflowUID"])]
    cli("status", child, "--sequence", str(x["sequence"]), "-o", "json")
    before = read()
    assert x["workflowUID"] == gate["workflowUID"]
    remove_review(x, gate["approval"]["preview"]["sha256"])
    assert read() == before
    k("-n", EXEC, "delete", v.b.native(), x["workflow"], "--cascade=foreground", "--timeout=120s")
    assert not k("-n", EXEC, "get", v.b.native(), x["workflow"], "--ignore-not-found", "-o", "name").stdout
    v.replace_leader()
    assert native_history() == []
    cli("status", child, "--sequence", str(x["sequence"]), "-o", "json", reject=True)
    print("PASS native history and sequence before and after GC", x["workflowUID"])
    assert read() == before and l.data(child) == "initial"
    print("PASS restricted current binding unchanged", uid, v.uid(child), x["workflowUID"], before)

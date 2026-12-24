"""Exercise opt-in Argo review integrity in a disposable Kind with private Moto objects."""

import hashlib
import json
import os

import benchmark as b
from lab import EXEC, LAB, NS, cli, data, done, get, k, new, pending, status


def corrupt_for_test(flow):
    # Resolve the native output and key from this execution only. Do not export the object content.
    runs = get("workflow", flow["workflow"], EXEC)
    assert runs["metadata"]["uid"] == flow["workflowUID"]
    ((node_id, artifact),) = [
        (node_id, a)
        for node_id, node in runs["status"]["nodes"].items()
        if node.get("type") == "Pod" and node.get("templateName") == "plan"
        for a in node.get("outputs", {}).get("artifacts", [])
        if a["name"] == "plan-review-text"
    ]
    key = artifact["s3"]["key"]
    expected = flow["workflow"] + "-plan-" + node_id.rsplit("-", 1)[-1]
    assert key == flow["workflow"] + "/" + expected + "/plan.txt", key
    pod = get("pod", expected, EXEC)
    assert any(
        ref["uid"] == flow["workflowUID"] and ref.get("controller")
        for ref in pod["metadata"]["ownerReferences"]
    )
    assert artifact["s3"].get("bucket", "iacstack-artifacts") == "iacstack-artifacts"
    k(
        "-n",
        EXEC,
        "exec",
        "deployment/artifact-store",
        "--",
        "python",
        "-c",
        """import sys,boto3,hashlib
client=boto3.client("s3",endpoint_url="http://127.0.0.1:9000",region_name="us-east-1",
                    aws_access_key_id="local",aws_secret_access_key="local")
o=dict(Bucket="iacstack-artifacts",Key=sys.argv[1])
raw=client.get_object(**o)["Body"].read()
assert hashlib.sha256(raw).hexdigest()==sys.argv[2]
client.put_object(**o,Body=bytes([raw[0]^1])+raw[1:])
assert client.get_object(**o)["Body"].read()!=raw
""",
        key,
        flow["approval"]["preview"]["sha256"],
    )


def main():
    assert (
        __debug__
        and LAB.startswith("iacstack-rfc005-007-")
        and k("config", "current-context").stdout.strip() == "kind-" + LAB
    )
    assert "pipelineruns.tekton.dev" not in k("get", "crds", "-o", "name").stdout
    evidence = {}
    for i, binary in enumerate(("terraform", "tofu")):
        b.lab.ENGINE = binary
        n = "compose-integrity-x" + str(i) + os.environ.get("SUFFIX", "")
        if not k("-n", NS, "get", "iacstack", n, "--ignore-not-found", "-o", "name").stdout:
            new(n, "review-", n)
        flow = pending(n)
        preview = flow["approval"]["preview"]
        assert preview["workflowUID"] == flow["workflowUID"]
        with b.review_access():
            plan = cli("plan", n)
            digest = hashlib.sha256(plan.encode()).hexdigest()
            token = flow["approval"]["planID"]
            assert digest == preview["sha256"] != token and n in plan
            assert plan == cli("artifacts", n, "--step", "plan", "--artifact", "plan-review-text")
            assert json.loads(cli("status", n, "-o", "json"))["capabilities"]["reviewDigest"]
            corrupt_for_test(flow)
            for op, args in [("plan", []), ("approve", ["--plan-id", token])]:
                cli(op, n, *args, reject=True)
            assert not status(n).get("claim") and not data(n)
            assert pending(n)["workflowUID"] == flow["workflowUID"]
            assert not k(
                "-n",
                NS,
                "get",
                "iacstackapproval",
                flow["approval"]["recordName"],
                "--ignore-not-found",
                "-o",
                "name",
            ).stdout
            cli("reject", n, "--plan-id", token)
        closed = done(n, expect=None)
        assert closed["closure"] == "Confirmed" and closed["reason"] == "ExecutionBlocked"
        assert (
            status(n)["result"]["reason"] == "ApprovalRejected" and not data(n) and not status(n).get("claim")
        )
        evidence[binary] = dict(
            uid=flow["workflowUID"],
            digest=digest,
            planID=token,
            corruptReadDenied=True,
            corruptApprovalDenied=True,
            typedRejection=True,
        )
        b.save("review-integrity", evidence)
        print("PASS", binary, flow["workflowUID"], flush=True)


if __name__ == "__main__":
    main()

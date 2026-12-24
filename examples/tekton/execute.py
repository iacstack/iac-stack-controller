"""Reference runner. Platform-owned PROFILE and POLICY never come from stack inputs."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

os.umask(0o077)
work = Path("/tmp" if os.environ["PROFILE"] == "day2" else "/workspace")
results = Path("/tekton/results")
scripts = Path("/runner/scripts")


def call(*args, payload=None):
    return subprocess.check_output(args, input=payload)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode()


def require(condition):
    if not condition:
        raise SystemExit("execution binding or plan mismatch")


req = json.loads(call("iacstack", "intent", "read"))
uid = os.environ["IACSTACK_WORKFLOW_UID"]
profile = os.environ["PROFILE"]
workflow = req["workflow"]
os.environ["WORKFLOW"] = workflow
intent = req["intent"]
source = intent["sourceRef"]
day2 = profile == "day2"
require(day2 or profile in ("terraform", "tofu"))
if day2:
    require(source == {"repository": "local", "path": "day2", "version": "v1"})
    require(intent["operation"] == "apply")
    binding = "workspace:" + intent["uid"]
else:
    os.environ.update(IAC_ENGINE=profile, AUTHORIZATION_ENABLED="true",
                      PUBLISH_REVIEW="true", APPROVAL_MODE="managed", TEKTON_RUN_UID=uid)
    binding = "kind:iacstack-quickstart/" + intent["stack"]
reference = req.get("pinnedReference", source["version"])
require(req.get("binding", binding) == binding)
identity = dict(uid=uid, workflow=workflow, intentHash=req["intentHash"],
                reference=reference, binding=binding)
plan = work / "change.plan"


def plan_id():
    if not day2:
        components = [sha(plan.read_bytes()), reference, binding, req["intentHash"], profile, uid]
        return sha(("\n".join(components) + "\n").encode())
    return sha(encode([identity, profile, sha(plan.read_bytes())]))


def receipt_plan():
    message = intent["inputs"]["message"]
    require(0 < len(message) <= 80 and message.isprintable())
    return ("Write workspace receipt for " + message + "\n").encode()


def prepare():
    if day2:
        review = receipt_plan()
        plan.write_bytes(review)
    else:
        for script in ("validate.sh", "plan.sh"):
            subprocess.run(["bash", scripts / script], check=True, stdout=subprocess.DEVNULL)
        if Path("/tmp/plan-exit").read_text().strip() == "0" and intent["operation"] == "apply":
            return dict(identity, decision="NoChanges")
        # Drop all resource values, names, identifiers and provider diagnostics.
        document = json.loads(subprocess.check_output([profile, "show", "-json", str(plan)],
                                                        cwd=work / "source" / source["path"]))
        actions = [item["change"]["actions"] for item in document.get("resource_changes", [])]
        require(all(action in {"no-op", "read", "create", "delete", "update", "forget"}
                    for group in actions for action in group))
        review = encode({"operation": intent["operation"], "actions": actions})
        require(plan_id() == Path("/tmp/plan-token").read_text().strip())
    decision = os.environ["POLICY"]
    if decision == "Deny":
        return dict(identity, decision=decision)
    require(decision in ("Allow", "RequireApproval") and 0 < len(review) <= 512 * 1024)
    token = plan_id()
    secret = dict(apiVersion="v1", kind="Secret", immutable=True,
                  metadata={"name": "review-" + workflow, "annotations": {
                      "iacstack.io/run-uid": uid, "iacstack.io/plan-id": token}},
                  data={"plan": base64.b64encode(review).decode()})
    saved = json.loads(call("kubectl", "create", "-f", "-", "-o", "json", payload=encode(secret)))
    signal = dict(identity, decision=decision, planID=token,
                  reviewDigest=sha(review), secretUID=saved["metadata"]["uid"])
    if decision == "RequireApproval":
        require(base64.b64decode(saved["data"]["plan"]) == review)
        preview = Path("/tmp/preview.txt")
        preview.write_bytes(review)
        call("iacstack", "approval", "request", "--plan-id", token, "--artifact", "plan",
             "--ttl", "1h", "--review-file", str(preview))
        signal["approval"] = json.loads(Path("/tmp/iacstack-approval-request").read_bytes())
    return signal


def apply():
    token = os.environ["PLAN_ID"]
    if day2:
        # The operation is deterministic, so a pending review needs no PVC.
        plan.write_bytes(receipt_plan())
    require(plan_id() == token)
    if day2:
        ready = plan.read_bytes()
        require(sha(encode([identity, profile, sha(ready)])) == token)
        call("iacstack", "authorization", "claim", "--token", token)
        receipt = work / "receipt"
        receipt.write_bytes(ready)
        require(receipt.read_bytes() == ready)
        call("iacstack", "result", "--outcome", "Verified")
    else:
        os.environ["TOKEN"] = token
        subprocess.run(["bash", scripts / "apply.sh"], check=True, stdout=subprocess.DEVNULL)
    (results / "result").write_bytes(Path("/tmp/execution-result").read_bytes())


if sys.argv[1] == "plan":
    signal = prepare()
    require(len(encode(signal)) <= 2700)
    (results / "signal").write_bytes(encode(signal))
    (results / "decision").write_text(signal["decision"])
    (results / "plan-id").write_text(signal.get("planID", "none"))
elif sys.argv[1] == "apply":
    apply()
else:
    raise SystemExit(2)

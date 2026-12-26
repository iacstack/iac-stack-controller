"""Native Tekton contract smoke in an existing dedicated Kind. No cloud or Terraform effects."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys
import time

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from adoption.typed.smoke import call, create, get, guard, require  # noqa: E402

EXAMPLES = HERE.parents[2] / "examples/tekton"
NS, EXEC = "production", "iacstack-execution"
ROLE = "iacstack-contract-role"
PRODUCERS = {"publish": "plan", "review": "approval", "write": "apply"}
HUMAN = ("approved", "rejected", "restored")
NEGATIVE = ("skipped-gate", "missing-gate", "bad-signal")
CASES = HUMAN + ("skipped-gate", "missing-gate", "direct", "allowed-branch", "deny",
                 "bad-signal", "matrix", "failed-finally")
RECEIPT = b"Write workspace receipt for ready\n"

# The existing Day-2 runner checks the plan binding and consumes the claim
# before writing /tmp/receipt. Persist exactly those synthetic bytes externally
# for independent verification. Use only its existing create-only Secret RBAC.
PUBLISH_RECEIPT = """
receipt = Path("/tmp/receipt").read_bytes()
require(receipt == receipt_plan())
claimed = json.loads(call("kubectl", "-n", intent["namespace"], "get", "iacstack", intent["stack"],
                          "-o", "json"))["status"]
claim = claimed["claim"]
require(claim["workflowUID"] == uid and claim["authorization"] == os.environ["PLAN_ID"])
require(claim["intentHash"] == req["intentHash"])
effect = dict(apiVersion="v1", kind="Secret", immutable=True,
              metadata={"name": "receipt-" + workflow, "annotations": {
                  "iacstack.io/run-uid": uid, "iacstack.io/claim-uid": claim["uid"],
                  "iacstack.io/apply-uid": claimed["execution"]["children"]["apply"]}},
              data={"receipt": base64.b64encode(receipt).decode()})
call("kubectl", "create", "-f", "-", payload=encode(effect))
"""

# Between decision delivery and the mutation TaskRun, no grant is legitimate.
BEFORE_APPLY = """
import json, os, subprocess, sys
name = sys.argv[1] if len(sys.argv) == 2 else json.loads(os.environ["INTENT"])["intent"]["stack"]
status = json.loads(subprocess.check_output(
    ["kubectl", "-n", "production", "get", "iacstack", name, "-o", "json"]))["status"]
run = status["execution"]
if run.get("grant") or run.get("authorization") or status.get("claim"):
    raise SystemExit(22)
"""


def example(name):
    return yaml.safe_load((EXAMPLES / name).read_text(encoding="utf-8"))


def producers(spec):
    """Keep literal controls untouched. Transform only the selected test definition."""
    plan, gate, apply = spec["tasks"]
    for task, renamed in zip(spec["tasks"], PRODUCERS):
        role = task["name"]
        require(role == PRODUCERS[renamed])
        task["name"] = renamed
        task["params"].insert(0, dict(name=ROLE, value="v1." + role))
        for param in task["params"]:
            param["value"] = param["value"].replace("tasks.plan.", "tasks.publish.")
        if role != "plan":
            task["when"][0]["input"] = "$(tasks.publish.results.decision)"
        if role == "approval":
            continue
        inline = task["taskSpec"]
        inline["params"].append(dict(name=ROLE, type="string"))
    apply["runAfter"] = ["review"]
    return plan, gate, apply


ANALYZE = """
import hashlib, json, pathlib, sys
root = pathlib.Path("/workspace")
policy = (root / "policy-input.json").read_bytes()
changes = json.loads(policy)["changes"]
if sys.argv[1] == "scan":
    if any(c["address"] != "kubernetes_config_map_v1.example" for c in changes):
        raise SystemExit(23)
    value = hashlib.sha256((root / "change.plan").read_bytes() + policy).hexdigest()
else:
    value = str(len(changes))
pathlib.Path("/tekton/results/evidence").write_text(value)
"""
VERIFY = """
import json, os, subprocess
intent = json.loads(os.environ["INTENT"])["intent"]
raw = subprocess.check_output(["kubectl", "-n", "iacstack-quickstart", "get", "cm", intent["stack"], "-o", "json"])
if json.loads(raw)["data"]["message"] != intent["inputs"]["message"]:
    raise SystemExit(24)
"""


def compose(spec, image):
    """Split the real Kind provider fixture at its existing plan/OPA boundary."""
    save = copy.deepcopy(spec["tasks"][0])
    save["name"] = "save-plan"
    save["taskSpec"].pop("results")
    save["taskSpec"]["steps"][0]["env"].append(dict(name="PARITY_STAGE", value="save"))
    plan, gate, apply = producers(spec)
    analyses = []
    for part in ("scan", "count"):
        step = dict(name=part, image=image, imagePullPolicy="Never", command=["python3", "-B", "-c", ANALYZE, part])
        analyses.append(dict(name=part, runAfter=["save-plan"], workspaces=save["workspaces"],
                             taskSpec=dict(steps=[step], workspaces=save["taskSpec"]["workspaces"],
                                           results=[dict(name="evidence", type="string")])))
        plan["params"].append(dict(name=part, value="$(tasks." + part + ".results.evidence)"))
        plan["taskSpec"]["params"].append(dict(name=part, type="string"))
        plan["taskSpec"]["steps"][0]["env"].append(dict(name="PARITY_" + part.upper(), value="$(params." + part + ")"))
    plan["taskSpec"]["steps"][0]["env"].append(dict(name="PARITY_STAGE", value="publish"))
    # This task runs after delivery but before any TaskRun permitted to claim.
    target = dict(name="inspect-target", runAfter=["review"], when=apply["when"], taskSpec={
        "params": [dict(name="intent", type="string")], "steps": [
            dict(name="inspect", image=image, imagePullPolicy="Never",
                 command=["python3", "-B", "-c", BEFORE_APPLY],
                 env=[dict(name="INTENT", value="$(params.intent)")])]},
        params=[dict(name="intent", value="$(params.intent)")])
    apply["runAfter"] = ["inspect-target"]
    apply["taskSpec"]["steps"].append(dict(name="verify-target", image=image, imagePullPolicy="Never",
                                           command=["python3", "-B", "-c", VERIFY],
                                           env=[dict(name="INTENT", value="$(params.intent)")]))
    spec["tasks"] = [save, *analyses, plan, gate, target, apply]
    spec["finally"] = [dict(name="notify", taskSpec=dict(steps=[
        dict(name="notify", image=image, imagePullPolicy="Never", command=["python3", "-c", "pass"])]))]


def pipeline(case, name, image):
    """Derive the native graph from the repository's literal control, keeping its wire contract."""
    require(case in CASES and re.fullmatch(r"[a-z0-9./:_-]+(?:@sha256:[a-f0-9]{64})?", image))
    doc = example("pipeline.yaml")
    doc["metadata"].update(name=name, namespace=EXEC)
    spec = doc["spec"]
    plan, gate, apply = producers(spec)
    script = (EXAMPLES / "execute.py").read_text(encoding="utf-8")
    require("$(" not in script)  # static source only, no Tekton substitutions in Python
    policy = "RequireApproval" if case in HUMAN + ("skipped-gate", "missing-gate") else (
        "Deny" if case in ("deny", "bad-signal") else "Allow")
    for task in (plan, apply):
        role = PRODUCERS[task["name"]]
        inline = task["taskSpec"]
        step = inline["steps"][0]
        program = script
        if role == "apply":
            program += PUBLISH_RECEIPT
        elif case == "bad-signal":
            # Contradiction in real results of a harmless Deny producer. Never edit status.
            program += '\n(results / "decision").write_text("NoChanges")\n'
        step.update(name="execute-" + role, image=image, imagePullPolicy="Never",
                    command=["python3", "-B", "-c", program, role])
        for var in step["env"]:
            if var["name"] == "POLICY":
                var["value"] = policy

    def step(label, program, *args):
        return dict(name=label, image=image, imagePullPolicy="Never",
                    command=["python3", "-B", "-c", program, *args])

    def helper(label, program, *args):
        return dict(name=label, taskSpec=dict(steps=[step(label, program, *args)]))

    # A same-named result from an auxiliary task is never contractual evidence.
    preflight = helper("preflight", 'from pathlib import Path; Path("/tekton/results/result").write_text("ok")')
    preflight["taskSpec"]["results"] = [dict(name="result", type="string")]
    plan["runAfter"] = ["preflight"]
    tasks = [preflight, plan]
    if case == "skipped-gate":
        gate["when"][0]["values"] = ["Allow"]
    if case not in ("direct", "missing-gate", "failed-finally", "matrix"):
        tasks.append(gate)
    if case == "skipped-gate":
        # Even if runAfter admits the successor of a skipped gate, no grant is allowed.
        apply["runAfter"] = ["review"]
    else:
        inspect = helper("inspect-target", BEFORE_APPLY, name)
        inspect["runAfter"] = [tasks[-1]["name"]]
        inspect["when"] = apply["when"]
        tasks.append(inspect)
        apply["runAfter"] = ["inspect-target"]
    apply["taskSpec"]["steps"].insert(0, step("prepare", "import shutil; assert shutil.which('iacstack')"))
    tasks.append(apply)
    if case == "matrix":
        parallel = helper("scan", "import sys; assert sys.argv[1] in ('a','b')", "$(params.shard)")
        parallel["matrix"] = dict(params=[dict(name="shard", value=["a", "b"])])
        parallel["taskSpec"]["params"] = [dict(name="shard", type="string")]
        tasks.insert(1, parallel)
        plan["runAfter"].append("scan")
    spec["tasks"] = tasks
    spec["finally"] = [helper("notify", "raise SystemExit(7)" if case == "failed-finally" else "pass")]
    return doc


def cli(action, name, *args):
    return call("iacstack", action, name, "-n", NS, *args)


def optional(ns, resource, name):
    out = call("-n", ns, "get", resource, name, "--ignore-not-found", "-o", "json")
    return json.loads(out) if out else None


def state(obj):
    condition, = [c for c in obj["status"]["conditions"] if c["type"] == "Succeeded"]
    return condition["status"]


def named(items):
    index = {item["name"]: item["value"] for item in items}
    require(len(index) == len(items))
    return index


def children(pr):
    tasks = {}
    for ref in pr["status"]["childReferences"]:
        role = PRODUCERS.get(ref["pipelineTaskName"])
        if not role:
            continue
        kind = "CustomRun" if role == "approval" else "TaskRun"
        require(role not in tasks and ref["kind"] == kind)
        task = get(EXEC, kind.lower() + "s.tekton.dev", ref["name"])
        owner, = [o for o in task["metadata"]["ownerReferences"] if o.get("controller")]
        require(owner["uid"] == pr["metadata"]["uid"] and owner["kind"] == "PipelineRun")
        spec = task["spec"]
        require(spec["serviceAccountName"] == "iacstack-runner" and not task["status"].get("retriesStatus"))
        params = named(spec["params"])
        require(params[ROLE] == "v1." + role)
        if role != "approval":
            require(params["uid"] == owner["uid"] and params["intent"] == named(pr["spec"]["params"])["intent"])
        tasks[role] = task
    return tasks


def check_steps(name, tasks):
    rows = cli("steps", name, "--verbose").splitlines()
    require(rows[0].split("\t") == ["STEP", "NAME", "SUCCEEDED", "NODE_ID", "TYPE"])
    expected = {(role, t["metadata"]["uid"], t["kind"]) for role, t in tasks.items()}
    actual = [(r, uid, kind) for r, _, _, uid, kind in (row.split("\t") for row in rows[1:])]
    require(len(actual) == len(expected) and set(actual) == expected)


def decide(name, run, case):
    pr = get(EXEC, "pipelineruns.tekton.dev", run["workflow"])
    tasks = children(pr)
    require(state(pr) == "Unknown" and set(tasks) == {"approval", "plan"})
    gate = tasks["approval"]
    approval = run["approval"]
    require(gate["apiVersion"] == "tekton.dev/v1beta1" and state(gate) == "Unknown")
    require(gate["metadata"]["uid"] == approval["nodeID"] == run["children"]["approval"])
    require(named(gate["spec"]["params"])["plan-id"] == approval["planID"])
    require(run["workflowUID"] == pr["metadata"]["uid"] == approval["preview"]["workflowUID"])
    if case == "restored":
        # This case runs only on the guarded, dedicated development cluster.
        # Removing the definition must not retarget a frozen gate.
        template = get(EXEC, "pipelines.tekton.dev", name)
        require(template["metadata"]["uid"] == run["integration"]["registration"]["templateUID"])
        call("-n", EXEC, "delete", "pipelines.tekton.dev", name)
        call("-n", "platform-system", "rollout", "restart", "deployment/iacstack-controller")
        call("-n", "platform-system", "rollout", "status", "deployment/iacstack-controller",
             "--timeout=120s", timeout=130)
        current = get(NS, "iacstack", name)["status"]["execution"]
        require(current["workflowUID"] == run["workflowUID"] and current["children"] == run["children"])
        require(current["approval"]["planID"] == approval["planID"] and current["approval"]["pending"])
    check_steps(name, tasks)
    raw = cli("plan", name).encode()
    require(raw == RECEIPT and hashlib.sha256(raw).hexdigest() == approval["preview"]["sha256"])
    require(cli("artifacts", name, "--step", "plan", "--artifact", "plan").encode() == raw)
    pods = get(EXEC, "pods", "-l", "tekton.dev/pipelineRun=" + run["workflow"])["items"]
    require(pods and all(p["status"]["phase"] == "Succeeded" for p in pods))
    require(not optional(NS, "iacstackclaim", "claim-" + run["workflow"]))
    require(not optional(EXEC, "secret", "receipt-" + run["workflow"]))
    cli("approve" if case in ("approved", "restored") else "reject", name, "--plan-id", approval["planID"])


def finished(name, uid, case):
    waiting = case in HUMAN
    end = time.monotonic() + 300
    while time.monotonic() < end:
        stack = get(NS, "iacstack", name)
        require(stack["metadata"]["uid"] == uid)
        status = stack.get("status", {})
        run = status.get("execution", {})
        require(run.get("sequence", 1) == 1)
        if waiting or case in ("skipped-gate", "missing-gate", "rejected", "deny", "bad-signal"):
            require(not run.get("grant") and not run.get("authorization") and not status.get("claim"))
        if run.get("grant"):
            require(run["children"]["apply"])
        if run.get("closure") in ("Confirmed", "Unknown"):
            require(not waiting)
            return status
        if waiting and run.get("approvalState") == "Pending" and run["approval"]["pending"]:
            decide(name, run, case)
            waiting = False
        time.sleep(2)
    raise TimeoutError()


def verify(case, name, status, template_uid):
    run = status["execution"]
    wf = run["workflow"]
    pr = get(EXEC, "pipelineruns.tekton.dev", wf)
    require(pr["metadata"]["uid"] == run["workflowUID"])
    if template_uid:
        require(run["integration"]["registration"]["templateUID"] == template_uid)
    else:
        require(run["integration"]["pipelineRef"] == name)
    tasks = children(pr)
    plan = tasks["plan"]
    require(state(plan) == "True")
    results = named(plan["status"]["results"])
    signal = json.loads(results["signal"])
    require(signal["uid"] == run["workflowUID"] and signal["intentHash"] == run["intentHash"])
    token = results["plan-id"]
    if case in HUMAN:
        gate = tasks["approval"]
        decision = "Approve" if case in ("approved", "restored") else "Reject"
        require(named(gate["status"]["results"])["decision"] == decision)
        accepted = run["acceptedApproval"]
        require(accepted["nodeID"] == gate["metadata"]["uid"] and accepted["planID"] == token)
        require(accepted["reviewDigest"] == signal["reviewDigest"] and accepted["decision"] == decision)
        require(get(NS, "iacstackapproval", accepted["recordName"])["metadata"]["uid"] == accepted["recordUID"])
    else:
        require("approval" not in tasks and not run.get("acceptedApproval"))
    request = optional(NS, "iacstackclaim", "claim-" + wf)
    effect = optional(EXEC, "secret", "receipt-" + wf)
    if case in ("skipped-gate", "missing-gate", "rejected", "deny", "bad-signal"):
        require(not request and not effect and run["closure"] == "Confirmed")
        if case in ("skipped-gate", "missing-gate", "bad-signal"):
            require(run["reason"] == "InvalidExecutionContract")
            if case == "skipped-gate":
                require(any(t["name"] == "review" for t in pr["status"]["skippedTasks"]))
            if case == "bad-signal":
                require(results["decision"] != signal["decision"])
        else:
            require("apply" not in tasks and run["reason"] == "ExecutionBlocked")
        return
    require(request and effect and effect["immutable"])
    claim = status["claim"]
    require(claim["uid"] == request["metadata"]["uid"] and claim["grantID"] == request["spec"]["grantID"])
    require(claim["workflowUID"] == run["workflowUID"] and claim["intentHash"] == run["intentHash"])
    require(claim["authorization"] == token == signal["planID"] == request["spec"]["authorization"])
    require(named(tasks["apply"]["spec"]["params"])["plan-id"] == token)
    annotations = effect["metadata"]["annotations"]
    require(annotations["iacstack.io/run-uid"] == run["workflowUID"])
    require(annotations["iacstack.io/claim-uid"] == claim["uid"])
    require(annotations["iacstack.io/apply-uid"] == tasks["apply"]["metadata"]["uid"])
    require(base64.b64decode(effect["data"]["receipt"]) == RECEIPT)
    require(state(tasks["apply"]) == "True")
    require(run["children"] == {role: t["metadata"]["uid"] for role, t in tasks.items()})
    check_steps(name, tasks)
    refs = [r["pipelineTaskName"] for r in pr["status"]["childReferences"]]
    require(refs.count("notify") == refs.count("write") == refs.count("inspect-target") == 1)
    if case == "matrix":
        require(refs.count("scan") == 2)
        # Only the caller reads logs. An ambiguous matrix or multi-step
        # selector must not silently choose one shard or container.
        cli("logs", name, "--step", "preflight")
        cli("logs", name, "--step", "write", "--container", "step-prepare")
        for task in ("write", "scan"):
            call("iacstack", "logs", name, "-n", NS, "--step", task, expected=1)
    if case == "failed-finally":
        require(state(pr) == "False" and run["reason"] == "OutcomeUncertain")
        require(run["closure"] == "Unknown" and not run.get("retryEligible"))
    else:
        require(state(pr) == "True" and run["closure"] == "Confirmed" and run["reason"] == "Verified")
        require(status["result"]["outcome"] == "Verified")


def exercise(case, name, image=None):
    require(case != "restored" or image)
    template = create(pipeline(case, name, image)) if image else None
    stack = example("day2.yaml")
    stack["metadata"]["name"] = name
    spec = stack["spec"]
    spec["workflowRef"]["name"] = name
    spec["reconciliation"] = dict(retryPolicy=dict(strategy="None", maxRetries=0))
    uid = create(stack)["metadata"]["uid"]
    verify(case, name, finished(name, uid, case), template["metadata"]["uid"] if template else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--case", action="append", choices=CASES)
    args = parser.parse_args()
    case = "setup"
    try:
        guard(args.cluster)
        suffix = secrets.token_hex(3)
        for case in args.case or ("approved", "skipped-gate"):
            exercise(case, "role-" + case + "-" + suffix, args.image)
            print(f"PASS case={case} engine=tekton binary=day2 child=PipelineRun check=contract", flush=True)
    except Exception as exc:
        trace = exc.__traceback__
        line = 0
        while trace:
            if trace.tb_frame.f_code.co_filename == __file__:
                line = trace.tb_lineno
            trace = trace.tb_next
        print(f"FAIL case={case} engine=tekton binary=day2 child=PipelineRun check=line_{line}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

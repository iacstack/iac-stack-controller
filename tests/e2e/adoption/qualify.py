"""Private Kind assertions. Never emit Kubernetes objects, reviews, logs or process output."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import yaml


HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "website/static/examples/kind-lab"
PLATFORM, ARGO, TARGET = "platform-system", "argo-workflows", "iacstack-quickstart"
STACK, REQUEST = "hello-stack", "adoption-noop"
REVIEWED = "Reviewed in Kind"


def require(condition):
    if not condition:
        raise AssertionError()


@contextmanager
def case(name, check):
    label = f"case={name} engine=argo binary=tofu child=none check={check}"
    try:
        yield
    except Exception as exc:
        # Report only our assertion site. Exceptions can contain command output.
        trace = exc.__traceback__
        line = 0
        while trace:
            code = trace.tb_frame.f_code
            if code.co_filename == __file__ and code.co_name not in {"require", "command", "cli", "kube", "get", "wait"}:
                line = trace.tb_lineno
            trace = trace.tb_next
        print("FAIL", label.split("check=")[0] + f"check=line_{line}", flush=True)
        raise
    print("PASS", label, flush=True)


def command(*args, data=None, code=0, error=None, timeout=90):
    result = subprocess.run(args, input=data, capture_output=True, encoding="utf-8", timeout=timeout)
    require(result.returncode == code)
    if error:
        require(error in result.stderr)
    return result.stdout


def kube(*args, ns=PLATFORM, **kwargs):
    return command("kubectl", "-n", ns, *args, **kwargs)


def get(resource, *names, ns=PLATFORM):
    return json.loads(kube("get", resource, *names, "-o", "json", ns=ns))


def cli(action, *args, **kwargs):
    return command("kubectl", "iacstack", action, STACK, "-n", PLATFORM, *args, **kwargs)


def stack():
    return get("iacstack", STACK)["status"]


def wait(path, value, resource="iacstack/" + STACK, seconds=300):
    kube("wait", resource, "--for=jsonpath={.status." + path + "}=" + str(value),
         f"--timeout={seconds}s", timeout=seconds + 15)


def patch(**changes):
    return json.loads(kube("patch", "iacstack", STACK, "--type=merge",
                           "-p", json.dumps({"spec": changes}), "-o", "json"))


def runner_template(cluster):
    template = (LAB / "opa-pvc.yaml").read_text()
    template, count = re.subn(r"ghcr.io/iacstack/iacstack-runner-opentofu:[\w.-]+",
                              "adoption-runner:" + cluster, template)
    require(count > 0 and "ghcr.io/iacstack/iacstack-runner" not in template)
    docs = list(yaml.safe_load_all(template))
    workflow, = [doc for doc in docs if doc and doc["kind"] == "WorkflowTemplate"]
    prepared = set()
    for step in workflow["spec"]["templates"]:
        if step["name"] in ("plan", "apply"):
            container = step["container"]
            require(container["image"] == "adoption-runner:" + cluster)
            require(container["command"] in (["bash"], ["bash", "-c"]))
            # Preserve both the inline and the file-backed version of this fixture.
            container["command"] = ["bash", "-ec", (HERE.parent / "prepare-step.sh").read_text(),
                                    "--", *container["command"][1:]]
            prepared.add(step["name"])
    require(prepared == {"plan", "apply"})
    return yaml.safe_dump_all(docs, sort_keys=False)


def fixture(cluster, image, account_uid):
    values = yaml.safe_load((LAB / "quickstart-values.yaml").read_text())
    require(values["workflows"] == [] and len(values["nativeWorkflows"]) == 1)
    values["image"] = dict(repository="adoption-controller", tag=cluster, pullPolicy="Never")
    values["nativeWorkflows"][0]["check"] = dict(
        image=image, serviceAccountName="check-readonly", serviceAccountUID=account_uid,
        executorServiceAccountName="check-results")
    manifest = yaml.safe_load((LAB / "opa-pvc-stack.yaml").read_text())
    manifest["apiVersion"] = "iacstack.io/v1beta1"
    # The stock create is Auto. A non-default message requires managed approval.
    manifest["spec"]["inputs"]["message"] = REVIEWED
    return values, manifest


def bootstrap(cluster, image):
    require(re.fullmatch(r"iacstack-adopt-[a-f0-9-]{12}", cluster))
    require(command("kubectl", "config", "current-context").strip() == "kind-" + cluster)
    require(re.fullmatch(r"docker\.io/library/adoption-check@sha256:[a-f0-9]{64}", image))
    command("kubectl", "apply", "-f", "-", data=runner_template(cluster))
    observer = (HERE / "check/observer.yaml").read_text().replace("CHECK_IMAGE", image)
    command("kubectl", "create", "-f", "-", data=observer)
    uid = get("sa", "check-readonly", ns=ARGO)["metadata"]["uid"]
    values, manifest = fixture(cluster, image, uid)
    command("helm", "install", "iacstack-controller", "charts/iacstack-controller", "-n", PLATFORM,
            "-f", "-", "--wait", "--timeout", "5m", data=json.dumps(values), timeout=330)
    name = manifest["spec"]["workflowRef"]["name"]
    discovery = json.loads(command("kubectl", "iacstack", "workflows", "describe", name,
                                   "-n", ARGO, "-o", "json"))
    require(discovery["name"] == name and discovery["engine"] == "argo")
    created = json.loads(kube("create", "-f", "-", "-o", "json", data=json.dumps(manifest)))
    return manifest, created["metadata"]["uid"], discovery["uid"]


def can(account, verb, resource, allowed, ns=PLATFORM):
    actual = kube("auth", "can-i", verb, resource, "--as=system:serviceaccount:" + ARGO + ":" + account,
                  code=0 if allowed else 1, ns=ns)
    require(actual.strip() == ("yes" if allowed else "no"))


def pending(sequence):
    wait("execution.approvalState", "Pending")
    run = stack()["execution"]
    gate = run["approval"]
    require(run["sequence"] == sequence and gate["pending"] and gate["planID"])
    require(run["workflowUID"] == gate["workflowUID"] == gate["preview"]["workflowUID"])
    return run


def review(run, expected):
    gate = run["approval"]
    data = cli("plan").encode()
    require(hashlib.sha256(data).hexdigest() == gate["preview"]["sha256"])
    require(len(data) == gate["preview"]["size"] and expected.encode() in data)
    require(b"kubernetes_service_account_v1.example" in data)


def wrong_plan(plan):
    cli("approve", "--plan-id", plan, code=5,
        error="decision does not match the reviewed plan or required fields")


def restart_controller():
    deployment = "deployment/iacstack-controller"
    kube("rollout", "restart", deployment)
    kube("rollout", "status", deployment, "--timeout=180s", timeout=195)


def approval_metric():
    # Only the isolated test operator reads this endpoint. Runners do not get
    # proxy access. Wait for the cache after rollout, then require a real gate.
    path = f"/api/v1/namespaces/{PLATFORM}/services/http:iacstack-controller-metrics:metrics/proxy/metrics"
    state = f'iacstack_stack_state{{namespace="{PLATFORM}",stack="{STACK}",state="approval"}} 1'
    prefix = f'iacstack_approval_wait_start_timestamp_seconds{{namespace="{PLATFORM}",stack="{STACK}"}} '
    for _ in range(15):
        lines = command("kubectl", "get", "--raw", path).splitlines()
        timestamps = [float(line[len(prefix):]) for line in lines if line.startswith(prefix)]
        if state in lines and len(timestamps) == 1 and timestamps[0] > 0:
            return timestamps[0]
        time.sleep(1)
    raise AssertionError("missing bound approval metric")


def verify_gate(template_uid):
    can(TARGET, "create", "iacstackclaims.iacstack.io", True)
    for account in ("check-readonly", "check-results"):
        can(account, "create", "iacstackclaims.iacstack.io", False)
        can(account, "patch", "serviceaccounts", False, TARGET)
    can("check-results", "create", "workflowtaskresults.argoproj.io", True, ARGO)
    first = pending(1)
    binding = first["integration"]
    require(binding["registration"]["templateUID"] == template_uid)
    require(binding["controllerClaim"] and binding["reviewDigest"] and stack()["capabilities"]["check"])
    require(cli("status") and cli("steps") and cli("logs", "--step", "plan"))
    review(first, REVIEWED)
    since = approval_metric()
    updated = patch(reconciliation={"driftCheckInterval": "1h", "retryPolicy": {
        "strategy": "Fixed", "interval": "1m", "maxRetries": 1}})
    wait("observedGeneration", updated["metadata"]["generation"])
    restart_controller()
    wrong_plan("0" * 64)
    current = pending(1)
    require(approval_metric() == since)
    for field in ("workflowUID", "intentHash", "approval", "attempt", "integration"):
        require(current[field] == first[field])
    require(not get("iacstackapprovals")["items"] and not get("iacstackclaims")["items"])
    require(not kube("get", "sa", STACK, "--ignore-not-found", "-o", "name", ns=TARGET))
    return first


def decision(uid, run, verdict):
    gate = run["approval"]
    cli(verdict.lower(), "--plan-id", gate["planID"])
    wait("execution.closure", "Confirmed")
    current = stack()
    final = current["execution"]
    require(final["workflowUID"] == run["workflowUID"] and final["finishedAt"])
    receipt = get("iacstackapproval", gate["recordName"])
    spec = receipt["spec"]
    require(spec["decision"] == verdict and spec["stackUID"] == uid)
    require(spec["planID"] == gate["planID"] and spec["workflowUID"] == run["workflowUID"])
    require(spec["nodeID"] == gate["nodeID"])
    require(final["acceptedApproval"]["recordUID"] == receipt["metadata"]["uid"])
    if verdict == "Approve":
        require(spec["reviewDigest"] == gate["preview"]["sha256"])
    return current


def target(message):
    resource = get("sa", STACK, ns=TARGET)
    require(resource["metadata"]["annotations"]["message"] == message)
    require(resource["automountServiceAccountToken"] is False)
    return resource["metadata"]["uid"]


def sole_claim():
    claim, = get("iacstackclaims")["items"]
    return claim


def approve(uid, first):
    current = decision(uid, first, "Approve")
    require(current["execution"]["reason"] == "Verified")
    claim = sole_claim()
    spec = claim["spec"]
    require(spec["stackRef"]["uid"] == uid and spec["workflowUID"] == first["workflowUID"])
    require(spec["authorization"] == first["approval"]["planID"] and spec["intentHash"] == first["intentHash"])
    require(current["claim"]["uid"] == claim["metadata"]["uid"])
    require(get("pvc", "iacstack-kind-state", ns=ARGO)["status"]["phase"] == "Bound")
    require(current["resolvedSource"]["binding"].startswith(
        f"pvc:{ARGO}/iacstack-kind-state/{PLATFORM}/{STACK}/{uid}/"))
    return claim["metadata"]["uid"], target(REVIEWED)


def history(uid, *attempts):
    response = json.loads(cli("history", "-o", "json"))
    require(response["stackUID"] == uid and response["engine"] == "argo")
    require(response["latestSequence"] == len(attempts))
    require([(item["sequence"], item["uid"]) for item in response["items"]] ==
            [(run["sequence"], run["workflowUID"]) for run in reversed(attempts)])
    return response["items"]


def observe(uid, reason):
    wait("check.reason", reason, seconds=155)
    current = stack()
    receipt = current["check"]
    require(receipt["trigger"] == "DriftCheck" and receipt["closure"] == "Confirmed")
    require(current["driftPending"] is (reason == "ChangesDetected"))
    request = get("iacstackcheckrequest", receipt["name"])
    require(request["metadata"]["uid"] == receipt["uid"])
    spec, status = request["spec"], request["status"]
    require(spec["operation"] == "Check" and spec["stackRef"]["uid"] == uid)
    require(status["phase"] == "Succeeded" and status["reason"] == reason)
    require(status["closure"] == "Confirmed" and status["eventID"] == receipt["eventID"])
    require(status["workflowUID"] == receipt["workflowUID"])
    native = get("workflows.argoproj.io", status["workflow"], ns=ARGO)
    require(native["metadata"]["uid"] == status["workflowUID"] and native["status"]["phase"] == "Succeeded")
    require(native["metadata"]["annotations"]["iacstack.io/check-uid"] == receipt["uid"])
    body = native["spec"]
    require(body["serviceAccountName"] == "check-readonly" and body["automountServiceAccountToken"] is False)
    require(body["executor"]["serviceAccountName"] == "check-results")
    return receipt["uid"], status["workflowUID"]


def readonly(uid, first, claim_uid, resource_uid):
    kube("wait", "pod/observation", "--for=condition=Ready", "--timeout=90s", ns=TARGET, timeout=100)
    patch(reconciliation={"driftCheckMode": "ReadOnly", "driftCheckInterval": "1m"})
    before, original = observe(uid, "NoChanges")
    kube("annotate", "sa", STACK, "message=External observation", "--overwrite", ns=TARGET)
    after, drift = observe(uid, "ChangesDetected")
    require(before != after and original != drift)
    reset = patch(reconciliation={"driftCheckMode": None, "driftCheckInterval": None, "retryPolicy": None})
    wait("observedGeneration", reset["metadata"]["generation"])
    require(target("External observation") == resource_uid)
    require(sole_claim()["metadata"]["uid"] == claim_uid and len(get("iacstackapprovals")["items"]) == 1)
    history(uid, first)
    # An external operator restores the original value so that the next plan must be a no-op.
    kube("annotate", "sa", STACK, "message=" + REVIEWED, "--overwrite", ns=TARGET)


def event(uid, first, claim_uid):
    submitted = json.loads(cli("run", "--name", REQUEST, "-o", "json"))
    require(submitted["submission"] == "Created" and submitted["stack"]["uid"] == uid)
    ticket = "iacstackrunrequest/" + REQUEST
    wait("phase", "Running", resource=ticket)
    active = stack()["execution"]
    require(active["sequence"] == 2 and active["runRequest"]["uid"] == submitted["uid"])
    restart_controller()
    wait("phase", "Succeeded", resource=ticket)
    receipt = json.loads(command("kubectl", "iacstack", "request", REQUEST, "-n", PLATFORM, "-o", "json"))
    require(receipt["uid"] == submitted["uid"] and receipt["closure"] == "Confirmed")
    require(receipt["reason"] == "NoChanges" and receipt["workflow"]["uid"] == active["workflowUID"])
    repeat = json.loads(cli("run", "--name", REQUEST, "-o", "json"))
    require(repeat["submission"] == "Existing" and repeat["uid"] == submitted["uid"])
    # Drive another reconciliation deterministically instead of sleeping for an arbitrary period.
    edited = patch(reconciliation={"driftCheckInterval": "1h"})
    wait("observedGeneration", edited["metadata"]["generation"])
    kube("wait", "iacstack/" + STACK, "--for=condition=Ready", "--timeout=60s")
    run = stack()["execution"]
    require(run["sequence"] == 2 and run["trigger"] == "RunRequest" and run["reason"] == "RunSucceeded")
    require(run["workflowUID"] == active["workflowUID"] and run["runRequest"]["uid"] == submitted["uid"])
    require(run["binding"] == stack()["resolvedSource"]["binding"])
    require(sole_claim()["metadata"]["uid"] == claim_uid)
    require(history(uid, first, run)[0]["runRequest"]["uid"] == submitted["uid"])
    return run


def reject(manifest, uid, first, second, claim_uid, resource_uid):
    patch(inputs={"message": "Unapproved update"})
    last = pending(3)
    require(last["approval"]["planID"] != first["approval"]["planID"])
    review(last, "Unapproved update")
    wrong_plan(first["approval"]["planID"])
    terminal = decision(uid, last, "Reject")
    require(terminal["result"]["reason"] == "ApprovalRejected")
    require(target(REVIEWED) == resource_uid and sole_claim()["metadata"]["uid"] == claim_uid)
    require(len(get("iacstackapprovals")["items"]) == 2)
    items = history(uid, first, second, last)
    retained = json.loads(cli("status", "--sequence", "1", "-o", "json"))
    require(retained["items"] == items[-1:])
    require(cli("steps", "--sequence", "1", "--verbose"))
    require(cli("logs", "--sequence", "1", "--step", "plan"))
    # Keeping the original target and workflows in this lab must not make them
    # accessible as history of another stack with the same namespace/name.
    require(manifest["spec"]["lifecycle"]["deletionPolicy"] == "Retain")
    kube("delete", "iacstack", STACK, "--timeout=90s", timeout=100)
    manifest["spec"]["suspend"] = True
    replacement = json.loads(kube("create", "-f", "-", "-o", "json", data=json.dumps(manifest)))
    require(replacement["metadata"]["uid"] != uid)
    require(get("workflows.argoproj.io", first["workflow"], ns=ARGO)["metadata"]["uid"] == first["workflowUID"])
    require(not cli("logs", "--sequence", "1", "--step", "plan", code=5, error="sequence unavailable"))
    require(target(REVIEWED) == resource_uid)


def main():
    with case("bootstrap", "native_argo_pvc"):
        manifest, uid, template_uid = bootstrap(*sys.argv[1:])
    with case("review", "gate_restart_rbac"):
        first = verify_gate(template_uid)
    with case("approve", "claim_state"):
        claim_uid, resource_uid = approve(uid, first)
    with case("readonly", "drift_no_apply"):
        readonly(uid, first, claim_uid, resource_uid)
    with case("event", "no_duplicate"):
        second = event(uid, first, claim_uid)
    with case("reject", "history_identity"):
        reject(manifest, uid, first, second, claim_uid, resource_uid)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Focused checks for a fresh, isolated Kind using locally loaded candidate images."""
import argparse
import copy
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples/tekton"
NS, EXEC = "production", "iacstack-execution"
API = "iacstack.io/v1beta1"


def command(*args, data=None, fail=True):
    p = subprocess.run(args, input=data, capture_output=True, text=True, timeout=240)
    if fail and p.returncode:
        raise RuntimeError(f"{args[:4]}: {p.stderr[-480:]}")
    return p


def k(*args, data=None, fail=True):
    return command("kubectl", *args, data=data, fail=fail)


def get(kind, name="", namespace=NS):
    return json.loads(k("-n", namespace, "get", kind, *([name] if name else []), "-o", "json").stdout)


def apply(*docs):
    k("apply", "-f", "-", data=yaml.safe_dump_all(docs))


def cli(*args, reject=False):
    p = k("iacstack", *args, "-n", NS, fail=not reject)
    if reject and not p.returncode:
        raise AssertionError(f"unexpected success {args[:2]}")
    return p.stdout


def wait(fn, timeout=180):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(2)
    raise AssertionError(f"timeout at line {fn.__code__.co_firstlineno}")


def status(name):
    return get("iacstack", name).get("status", {})


def run(name):
    return status(name).get("execution", {})


def example(file):
    return yaml.safe_load((EXAMPLES / file).read_text())


def patch(name, **spec):
    k("-n", NS, "patch", "iacstack", name, "--type=merge", "-p", json.dumps(dict(spec=spec)))


def pipeline(alias, profile, runner):
    pipe = example("pipeline.yaml" if profile == "day2" else "terraform.yaml")
    pipe["metadata"].update(namespace=EXEC, name=alias)
    for task in pipe["spec"]["tasks"]:
        if task["name"] == "approval":
            if alias == "expire":
                task["timeout"] = "30s"
            continue
        step = task["taskSpec"]["steps"][0]
        step["image"] = runner
        for var in step["env"]:
            if var["name"] == "PROFILE":
                var["value"] = profile
            elif var["name"] == "POLICY" and alias == "deny":
                var["value"] = "Deny"
    apply(pipe)
    raw = json.dumps(get("pipeline", alias, EXEC)["spec"], separators=(",", ":"), sort_keys=True)
    return dict(name=alias, engine="tekton", namespace=EXEC, serviceAccountName="iacstack-runner",
                pipelineRef=dict(name=alias, sha256=hashlib.sha256(raw.encode()).hexdigest()),
                contract=dict(reviewDigest=True))


def setup():
    k("apply", "-f", str(ROOT / "config/crd"))
    k("apply", "-f", str(EXAMPLES / "rbac.yaml"))
    probe, role, binding = yaml.safe_load_all((EXAMPLES / "argo-window.yaml").read_text())
    for t in probe["spec"]["templates"][1:]:
        t["container"]["image"] = args.runner
    # The marker is a public contract value written and read back in the probe.
    ap = probe["spec"]["templates"][-1]["container"]
    ap["args"][0] = ap["args"][0].replace("iacstack result --outcome Verified", """
marker=$(printf '%s' "$INTENT" | jq -r '.intent.inputs.contract // "public-contract-v1"')
printf '%s' "$marker" > /tmp/contract
iacstack result --outcome Verified --outputs-sha256 "$(sha256sum /tmp/contract | cut -d' ' -f1)"
""")
    binding["subjects"].append(dict(kind="ServiceAccount", name="check-executor", namespace=EXEC))
    apply(probe, role, binding,
          dict(apiVersion="v1", kind="ServiceAccount", metadata=dict(name="checker", namespace=EXEC),
               automountServiceAccountToken=False),
          dict(apiVersion="v1", kind="ServiceAccount", metadata=dict(name="check-executor", namespace=EXEC)))
    # Argo v4.1.7 resolves the separate executor via this conventional
    # token Secret. It must only be mounted into the executor containers.
    apply(dict(apiVersion="v1", kind="Secret", type="kubernetes.io/service-account-token",
               metadata=dict(name="check-executor.service-account-token", namespace=EXEC,
                             annotations={"kubernetes.io/service-account.name": "check-executor"})))
    # Scoped to the synthetic target and the local Kubernetes backend.
    role = dict(apiVersion="rbac.authorization.k8s.io/v1", kind="Role",
                metadata=dict(name="target", namespace="iacstack-quickstart"),
                rules=[dict(apiGroups=[""], resources=["configmaps", "secrets"],
                            verbs=["get", "list", "create", "update", "delete", "patch"]),
                       dict(apiGroups=["coordination.k8s.io"], resources=["leases"],
                            verbs=["get", "list", "create", "update", "delete", "patch"])])
    apply(role, dict(apiVersion=role["apiVersion"], kind="RoleBinding", metadata=role["metadata"],
                     roleRef=dict(apiGroup="rbac.authorization.k8s.io", kind="Role", name="target"),
                     subjects=[dict(kind="ServiceAccount", name="iacstack-runner", namespace=EXEC)]))
    cfg = example("mixed.yaml")
    probe_alias = cfg["workflows"][1]
    probe_alias["check"] = dict(serviceAccountName="checker", executorServiceAccountName="check-executor",
                                serviceAccountUID=get("sa", "checker", EXEC)["metadata"]["uid"], image=args.check)
    cfg["workflows"] = [probe_alias] + [pipeline(alias, profile, args.runner) for alias, profile in
                                        [("governed-tekton", "day2"), ("expire", "day2"), ("deny", "day2"),
                                         ("terraform", "terraform"), ("tofu", "tofu")]]
    for alias in cfg["workflows"]:
        if alias["name"] == "tofu":
            alias["check"] = {k: v for k, v in probe_alias["check"].items()
                              if k != "executorServiceAccountName"}
    cfg.update(image=dict(repository=args.controller.split(":")[0], tag=args.controller.split(":")[1],
                          pullPolicy="Never"), controller=dict(watchAllNamespaces=False))
    install(cfg)


def install(cfg):
    command("helm", "upgrade", "--install", "candidate", str(ROOT / "charts/iacstack-controller"),
            "-n", NS, "-f", "-", "--wait", "--timeout", "180s", data=yaml.safe_dump(cfg))
    k("-n", NS, "rollout", "status", "deployment/candidate", "--timeout=120s")


def argo(name, parent=None):
    stack = example("drift.yaml")
    stack["metadata"]["name"] = name
    spec = stack["spec"]
    del spec["reconciliation"]
    if parent:
        spec["dependsOn"] = [dict(name=parent, checkOnOutputChange=True)]
    apply(stack)
    wait(lambda: run(name).get("reason") == "Verified")


def impact():
    argo("producer")
    argo("consumer", "producer")
    argo("leaf", "consumer")
    graph_read()
    assert status("producer")["outputEvidence"].get("changed") is None
    assert not get("iacstackcheckrequests")["items"]
    propagate()


def graph_read():
    graph = json.loads(cli("impact", "producer", "-o", "json"))
    assert [(r["name"], r["depth"]) for r in graph["descendants"]] == [("consumer", 1), ("leaf", 2)]
    assert "consumer" in cli("impact", "producer")


def propagate():
    before = run("consumer")["workflowUID"]
    seq = run("producer")["sequence"]
    marker = f"public-contract-v{seq+1}"
    patch("producer", inputs={"contract": marker})
    wait(lambda: status("producer").get("outputEvidence", {}).get("sequence") == seq+1)
    assert status("producer")["outputEvidence"]["sha256"] == hashlib.sha256(marker.encode()).hexdigest()
    source_uid = run("producer")["workflowUID"]

    def delivered():
        events = [q for q in get("iacstackcheckrequests")["items"]
                  if q["spec"].get("upstream", {}).get("workflowUID") == source_uid]
        if events and events[0].get("status", {}).get("phase") == "Succeeded":
            return events
    q, = wait(delivered)
    wait(lambda: status("consumer").get("check", {}).get("uid") == q["metadata"]["uid"]
         and status("consumer").get("check", {}).get("phase") == "Succeeded")
    assert q["status"]["reason"] == "ChangesDetected"
    assert q["spec"]["upstream"]["workflowUID"] == run("producer")["workflowUID"]
    assert q["spec"]["stackRef"]["uid"] == get("iacstack", "consumer")["metadata"]["uid"]
    assert run("consumer")["workflowUID"] == before and not status("leaf").get("check")
    wf = get("workflow", q["status"]["workflow"], EXEC)
    assert wf["spec"]["automountServiceAccountToken"] is False
    assert len(wf["spec"]["templates"]) == 1
    pod = get("pod", wf["metadata"]["name"], EXEC)
    main, = [c for c in pod["spec"]["containers"] if c["name"] == "main"]
    assert all(m["name"] != "exec-sa-token" for m in main.get("volumeMounts", []))
    print("evidence", q["metadata"]["uid"], q["status"]["workflowUID"], before)


def manual():
    old = run("consumer")["workflowUID"]
    label = os.environ.get("CHECK_NAME", "once")
    request = ["check", "consumer", "--name", label, "-o", "json"]
    submitted = json.loads(cli(*request))
    assert json.loads(cli(*request))["receipt"]["uid"] == submitted["receipt"]["uid"]
    wait(lambda: get("iacstackcheckrequest", label).get("status", {}).get("reason") == "NoChanges")
    assert run("consumer")["workflowUID"] == old
    assert k("-n", NS, "patch", "iacstackcheckrequest", label, "--type=merge", "-p",
             '{"spec":{"alias":"different"}}', fail=False).returncode != 0
    stale = copy.deepcopy(submitted["spec"])
    stale["stackRef"]["revisionAnnotation"] = "obsolete"
    apply(dict(apiVersion=API, kind="IaCStackCheckRequest", metadata=dict(namespace=NS, name="stale"), spec=stale))
    wait(lambda: get("iacstackcheckrequest", "stale").get("status", {}).get("reason") == "StaleTarget")
    for resource in ("iacstackclaims", "iacstackapprovals", "iacstackrunrequests", "iacstackretryrequests"):
        assert k("auth", "can-i", "create", resource, "-n", NS, "--as=system:serviceaccount:"+EXEC+":checker",
                 fail=False).stdout.strip() == "no"
    assert k("auth", "can-i", "patch", "iacstacks", "--subresource=status", "-n", NS,
             "--as=system:serviceaccount:"+EXEC+":iacstack-runner", fail=False).stdout.strip() == "no"
    cli("retry", "consumer", reject=True)


def tekton_check():
    name = "compose-tofu" + os.environ.get("SUFFIX", "")
    before = run(name)["workflowUID"]
    wait(lambda: status(name)["capabilities"]["check"])
    receipt = json.loads(cli("check", name, "--name", os.environ.get("CHECK_NAME", "inspect-tofu"),
                             "-o", "json"))["receipt"]
    def result():
        state = get("iacstackcheckrequest", receipt["name"]).get("status", {})
        if state.get("phase") in ("Blocked", "Failed", "Rejected"):
            raise AssertionError(state.get("reason"))
        return state if state.get("phase") == "Succeeded" else None
    state = wait(result)
    assert state["reason"] == "NoChanges" and state["engine"] == "tekton"
    native = get("pipelinerun", state["workflow"], EXEC)
    task, = native["status"]["childReferences"]
    assert task["kind"] == "TaskRun" and task["pipelineTaskName"] == "check"
    pod = get("pod", get("taskrun", task["name"], EXEC)["status"]["podName"], EXEC)
    assert pod["spec"]["automountServiceAccountToken"] is False
    assert run(name)["workflowUID"] == before
    print("checked", receipt["uid"], state["workflowUID"], before)


def metric_fixtures():
    for name, rec in [("scheduled", dict(driftCheckSchedule=dict(cron="0 0 * * *", timeZone="UTC"))),
                      ("invalid", dict(driftCheckSchedule=dict(cron="0 0 * * *", timeZone="invalid"))),
                      ("interval", dict(driftCheckInterval="10m")), ("disabled", {})]:
        s = example("drift.yaml")
        s["metadata"]["name"] = name
        s["spec"].update(suspend=True, reconciliation=rec)
        apply(s)
        wait(lambda: bool(status(name).get("conditions")))


def scrape(opening=None):
    pods = [p["metadata"]["name"] for p in get("pods")["items"]
            if p["metadata"]["name"].startswith("candidate-") and "deletionTimestamp" not in p["metadata"]]
    assert len(pods) == 2
    for pod in pods:
        data = k("get", "--raw", f"/api/v1/namespaces/{NS}/pods/{pod}:8080/proxy/metrics").stdout
        def read(key, *labels):
            rows = [line for line in data.splitlines() if line.startswith("iacstack_"+key+"{")
                    and all(label in line for label in labels)]
            assert len(rows) <= 1, (key, labels)
            return float(rows[0].split()[-1]) if rows else None
        assert "iacstack_resource_health_available 1" in data
        for name, value in [("scheduled", 1), ("invalid", None), ("interval", 1),
                            ("disabled", 0), ("trial", 0)]:
            current = read("drift_monitoring_configured", f'stack="{name}"')
            assert current == value, (pod, name, current)
        assert read("execution_engine", 'stack="trial"', 'engine="tekton"') == 1
        assert read("execution_engine", 'stack="producer"', 'engine="argo"') == 1
        assert read("execution_engine", 'stack="scheduled"', 'engine="unknown"') == 1
        assert read("retry_eligible", 'stack="producer"') == 0
        assert read("retry_eligible", 'stack="invalid"') is None
        assert read("check_requests", 'namespace="production"', 'phase="Succeeded"') >= 2
        assert read("next_remediation_window_timestamp_seconds", 'stack="trial"') is None
        if opening:
            assert read("next_remediation_window_timestamp_seconds", 'stack="probe"') == opening.timestamp()
        print("scraped", pod, "opening", opening, flush=True)


def queue():
    s = get("iacstack", "scheduled")
    caps = s["status"]["capabilities"]
    assert caps["check"] is True
    ref = dict(name="scheduled", uid=s["metadata"]["uid"], generation=s["metadata"]["generation"],
               revisionAnnotation="")
    spec = dict(operation="Check", stackRef=ref, **{key: caps[key] for key in ("intentHash", "alias", "integrationHash")})
    def create(idx):
        obj = dict(apiVersion=API, kind="IaCStackCheckRequest",
                   metadata=dict(name=f"batch-{idx:02}", namespace=NS), spec=spec)
        k("create", "-f", "-", data=json.dumps(obj))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(create, range(20)))
    def counts():
        items = [q["status"] for q in get("iacstackcheckrequests")["items"]
                 if q["metadata"]["name"].startswith("batch-") and "status" in q]
        assert all("workflow" not in q for q in items)
        return (sum(q["phase"] == "Waiting" for q in items), sum(q["reason"] == "QueueFull" for q in items))
    wait(lambda: counts() == (16, 4))
    print("pending, overflow", counts())
    assert not run("scheduled")
    cli("check", "compose-terraform", "--name", "unsupported", reject=True)
    # A revision change invalidates the queued snapshots, with no mutable execution.
    k("-n", NS, "annotate", "iacstack", "scheduled", "iacstack.io/revision=new")
    wait(lambda: counts() == (0, 4))
    assert not run("scheduled")



def window():
    cfg = json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)
    opening = datetime.now(timezone.utc) + timedelta(minutes=3)
    cfg["driftRemediationWindows"] = [dict(name="scheduled", kind="allow", namespaces=[NS],
        cron=opening.strftime("%M %H * * *"), duration="5m", timeZone="UTC")]
    install(cfg)
    apply(example("drift.yaml"))
    wait(lambda: run("probe").get("reason") == "Verified")
    first = run("probe")["workflowUID"]
    wait(lambda: run("probe").get("reason") == "WaitingForDriftRemediationWindow")
    x = json.loads(cli("status", "probe", "-o", "json"))["execution"]
    assert x["nextAllowedWindow"] == opening.strftime("%Y-%m-%dT%H:%M:00Z")
    assert not status("probe").get("claim")
    scrape(opening.replace(second=0, microsecond=0))
    print("closed", x["nextAllowedWindow"], first, x["workflowUID"], flush=True)
    wait(lambda: run("probe").get("reason") == "Verified" and run("probe")["sequence"] >= 3, 280)
    assert run("probe")["workflowUID"] != first and status("probe")["claim"]
    assert datetime.now(timezone.utc) >= opening.replace(second=0, microsecond=0)
    patch("probe", suspend=True)


def start(name, alias="governed-tekton"):
    stack = example("day2.yaml")
    stack["metadata"]["name"] = name
    stack["spec"]["workflowRef"]["name"] = alias
    apply(stack)
    cli("run", name, "--name", "run-" + name, "--input", "message=reviewed", "-o", "json")


def pending(name, old=None):
    def observe():
        x = run(name)
        if x.get("workflowUID") == old:
            return False
        if x.get("approvalState") == "Pending" and x.get("approval", {}).get("pending"):
            return x
        if x.get("closure") in ("Unknown", "Confirmed"):
            raise AssertionError(f"{name} terminated before review {x.get('reason')}")
    return wait(observe, 240)


def review(name, x):
    raw = cli("plan", name).encode()
    gate = x["approval"]
    assert gate["preview"]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert gate["preview"]["workflowUID"] == x["workflowUID"]
    assert gate["preview"]["sha256"] != gate["planID"]
    assert raw == cli("artifacts", name, "--step", "plan", "--artifact", "plan").encode()
    assert "approval" in cli("steps", name)
    assert json.loads(cli("status", name, "-o", "json"))["capabilities"]["reviewDigest"]
    print("review", name, x["workflowUID"], gate["nodeID"], gate["preview"]["sha256"], flush=True)
    return gate["planID"]


def finished(name):
    return wait(lambda: run(name).get("closure") == "Confirmed" and run(name), 240)


def ha_and_retry():
    name = os.environ.get("TRIAL", "trial")
    start(name)
    x = pending(name)
    token = review(name, x)
    cli("logs", name, "--step", "plan")
    wf = x["workflow"]
    tasks = get("taskruns", namespace=EXEC)["items"]
    assert len([t for t in tasks if t["metadata"]["labels"].get("tekton.dev/pipelineRun") == wf]) == 1
    assert not [p for p in get("pods", namespace=EXEC)["items"] if
                p["metadata"]["labels"].get("tekton.dev/pipelineRun") == wf and
                p["status"]["phase"] in ("Running", "Pending")]
    cli("retry", name, reject=True)

    def leader():
        return get("lease", "iacstack-controller.iacstack.io")["spec"].get("holderIdentity", "").split("_")[0]
    first = leader()
    assert first.startswith("candidate-")
    k("-n", NS, "delete", "pod", first, "--wait=false")
    wait(lambda: leader() and leader() != first)
    assert pending(name)["workflowUID"] == x["workflowUID"]
    # A real RBAC denial before claim leaves a technical failure.
    k("-n", NS, "delete", "rolebinding", "runner")
    try:
        cli("approve", name, "--plan-id", token)
        failed = finished(name)
        assert failed["reason"] == "ExecutionFailed" and not status(name).get("claim")
        wait(lambda: run(name).get("retryEligible") is True)
    finally:
        k("apply", "-f", str(EXAMPLES / "rbac.yaml"))
    cli("retry", name, "--execution-uid", "replaced", reject=True)
    attempt = json.loads(cli("retry", name, "--execution-uid", x["workflowUID"], "-o", "json"))
    cli("retry", name, "--execution-uid", x["workflowUID"], reject=True)
    next_run = pending(name, x["workflowUID"])
    assert next_run["sequence"] == x["sequence"] + 1
    new_token = review(name, next_run)
    assert new_token != token
    cli("approve", name, "--plan-id", token, reject=True)
    cli("approve", name, "--plan-id", new_token)
    verify_retry(name, attempt["name"], next_run["workflow"])


def verify_retry(name, request, workflow):
    current = finished(name)
    assert current["reason"] == "RunSucceeded" and current["requestResultReason"] == "Verified"
    wait(lambda: get("iacstackretryrequest", request)["status"]["phase"] == "Succeeded")
    assert get("iacstackrunrequest", "run-"+name)["status"]["phase"] == "Failed"
    assert status(name)["claim"]["workflow"] == workflow
    cli("retry", name, reject=True)


def negative(name):
    start(name, name if name in ("expire", "deny") else "governed-tekton")
    if name != "deny":
        x = pending(name)
        if name == "decline":
            cli("reject", name, "--plan-id", review(name, x))
        elif name == "tamper":
            secret = "review-" + x["workflow"]
            k("-n", EXEC, "delete", "secret", secret)
            k("-n", EXEC, "create", "secret", "generic", secret, "--from-literal=plan=altered")
            assert not cli("plan", name, reject=True)
            cli("approve", name, "--plan-id", x["approval"]["planID"], reject=True)
            cli("reject", name, "--plan-id", x["approval"]["planID"])
        elif name == "cancel":
            patch(name, suspend=True)
    x = finished(name)
    assert x["reason"] != "Verified" and not status(name).get("claim")
    assert not x.get("retryEligible") and "apply" not in x.get("children", {})
    if name != "deny":
        gate, = [c for c in get("customruns", namespace=EXEC)["items"]
                 if c["metadata"]["uid"] == x["children"]["approval"]]
        condition = gate["status"]["conditions"][0]
        assert condition["status"] == "False", condition
        if name in ("expire", "cancel"):
            assert condition["reason"] == ("CustomRunTimeout" if name == "expire" else "CustomRunCancelled")
        print("closed", condition["reason"], x["reason"])


def infrastructure(profile):
    name = "compose-" + profile + os.environ.get("SUFFIX", "")
    stack = yaml.safe_load((ROOT / "website/static/examples/quickstart/stack.yaml").read_text())
    stack["apiVersion"] = "iacstack.io/v1beta1"
    stack["metadata"].update(namespace=NS, name=name)
    stack["spec"]["workflowRef"]["name"] = profile
    stack["spec"]["sourceRef"]["version"] = "1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d"
    stack["spec"]["inputs"]["message"] = "local-" + profile
    apply(stack)
    x = pending(name)
    token = review(name, x)
    assert "create" in cli("plan", name)
    cli("approve", name, "--plan-id", token)
    assert finished(name)["reason"] == "Verified"
    assert status(name)["claim"]["workflow"] == x["workflow"]
    actual = get("cm", name, "iacstack-quickstart")
    assert actual["data"]["message"] == "local-" + profile
    assert any(name in s["metadata"]["name"] for s in get("secrets", namespace="iacstack-quickstart")["items"])
    print("verified", profile, actual["metadata"]["uid"], x["workflowUID"])


if __name__ == "__main__":
    cases = dict(tekton_check=tekton_check, graph=graph_read, propagate=propagate,
                 metrics=metric_fixtures, scrape=scrape, queue=queue, setup=setup, impact=impact,
                 manual=manual, window=window, retry=ha_and_retry,
                 terraform=lambda: infrastructure("terraform"), tofu=lambda: infrastructure("tofu"))
    for event in ["deny", "decline", "expire", "cancel", "tamper"]:
        cases[event] = lambda event=event: negative(event)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--check", required=True)
    parser.add_argument("--controller", required=True)
    parser.add_argument("scenarios", nargs="+", choices=cases)
    args = parser.parse_args()
    lab = Path(os.environ["KUBECONFIG"]).parent.name
    if (not __debug__ or not lab.startswith("iacstack-rfc005-007-") or
            k("config", "current-context").stdout.strip() != "kind-" + lab):
        raise SystemExit("Use an isolated RFC Kind kubeconfig and enable assertions")
    failed = []
    for scenario in args.scenarios:
        print("===", scenario, flush=True)
        try:
            cases[scenario]()
            print("PASS", scenario, flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            failed.append(scenario)
            print("FAIL", scenario, flush=True)
            if scenario == "setup":
                break
    raise SystemExit(bool(failed))

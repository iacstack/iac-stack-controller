"""Native Tekton acceptance in one disposable Kind, using the public CLI."""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import sys
import time
import traceback

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from parity.evidence import report
from parity import roles
import rfc_kind as r
from rfc_kind import (
    NS,
    EXEC,
    API,
    ROOT,
    k,
    cli,
    get,
    status,
    run,
    apply,
    command,
    wait,
    example,
    install,
    pending,
    patch,
    review,
)

D = Path(os.environ["D"])
LAB = os.environ["LAB"]
TARGET = "iacstack-quickstart"
REF = (D / "reference").read_text().strip()
RUNNER = (D / "runner").read_text().strip()
RBAC = "rbac.authorization.k8s.io/v1"
URL = "http://artifact-store.iacstack-execution.svc.cluster.local:9000"


def obj(kind, name, ns=NS, api=API, **fields):
    return dict(apiVersion=api, kind=kind, metadata=dict(namespace=ns, name=name), **fields)


def grant(ns, role, account, rules, source=EXEC):
    apply(
        obj("Role", role, ns, RBAC, rules=rules),
        obj(
            "RoleBinding",
            role,
            ns,
            RBAC,
            roleRef=dict(apiGroup=RBAC.split("/")[0], kind="Role", name=role),
            subjects=[dict(kind="ServiceAccount", name=account, namespace=source)],
        ),
    )


def alias(name, engine, policy, s3=False, *, fault=False):
    pipe = example("terraform.yaml")
    pipe["metadata"].update(namespace=EXEC, name=name)
    for t in pipe["spec"]["tasks"]:
        if t["name"] == "approval":
            continue
        step = t["taskSpec"]["steps"][0]
        step["image"] = RUNNER
        for var in step["env"]:
            if var["name"] == "PROFILE":
                var["value"] = engine
            if var["name"] == "POLICY":
                var["value"] = policy
        if fault and t["name"] == "plan":
            step["env"].append(dict(name="KIND_INTERRUPT", value="true"))
        if s3:
            env = dict(
                IACSTACK_BACKEND="s3",
                IACSTACK_S3_BUCKET="parity-state",
                IACSTACK_S3_REGION="us-east-1",
                IACSTACK_S3_PREFIX="state",
                AWS_REGION="us-east-1",
                AWS_EC2_METADATA_DISABLED="true",
                AWS_ENDPOINT_URL=URL,
                AWS_ENDPOINT_URL_S3=URL,
                AWS_ENDPOINT_URL_STS=URL,
                AWS_ENDPOINT_URL_IAM=URL,
                AWS_ACCESS_KEY_ID="local",
                AWS_SECRET_ACCESS_KEY="local",
            )
            step["env"].extend(dict(name=key, value=val) for key, val in env.items())
    if name == "composed-" + engine:
        roles.compose(pipe["spec"], RUNNER)
    cfg = register_pipeline(pipe)
    if name == engine:
        cfg["check"] = dict(
            serviceAccountName="checker",
            image=RUNNER,
            serviceAccountUID=get("sa", "checker", EXEC)["metadata"]["uid"],
        )
    return cfg


def register_pipeline(pipe):
    name = pipe["metadata"]["name"]
    apply(pipe)
    raw = json.dumps(get("pipeline", name, EXEC)["spec"], separators=(",", ":"), sort_keys=True)
    # Match Go encoding/json for the ASCII Python snippets in the Day-2 fixtures.
    raw = raw.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return dict(
        name=name,
        engine="tekton",
        namespace=EXEC,
        serviceAccountName="iacstack-runner",
        pipelineRef=dict(name=name, sha256=hashlib.sha256(raw.encode()).hexdigest()),
        contract=dict(reviewDigest=True),
    )


def validate_fixture(ref, runner):
    if not re.fullmatch(r"[0-9a-f]{40}", ref) or not re.fullmatch(
        r"docker\.io/library/parity-runner@sha256:[0-9a-f]{64}", runner
    ):
        raise ValueError("Unpinned Kind fixture")


def setup():
    assert "workflows.argoproj.io" not in k("get", "crds", "-o", "name").stdout
    k("apply", "-f", str(ROOT / "config/crd"))
    k("apply", "-f", str(r.EXAMPLES / "rbac.yaml"))
    apply(obj("ServiceAccount", "checker", EXEC, "v1", automountServiceAccountToken=False))
    verbs = ["get", "list", "create", "patch", "update", "delete"]
    grant(
        TARGET,
        "targets",
        "iacstack-runner",
        [
            dict(apiGroups=[""], resources=["configmaps", "secrets"], verbs=verbs),
            dict(apiGroups=["coordination.k8s.io"], resources=["leases"], verbs=verbs),
        ],
    )
    cfg = dict(
        defaultWorkflow="governed-tekton",
        controller=dict(watchAllNamespaces=False),
        image=dict(repository="parity-controller", tag=LAB, pullPolicy="Never"),
        workflows=[r.pipeline(a, "day2", RUNNER) for a in ("governed-tekton", "deny", "expire")],
    )
    for engine in ("terraform", "tofu"):
        for prefix, policy in [
            ("", "Allow"),
            ("review-", "RequireApproval"),
            ("policy-", "OPA"),
            ("s3-", "OPA"),
        ]:
            cfg["workflows"].append(alias(prefix + engine, engine, policy, prefix == "s3-"))
    if os.getenv("PARITY_COMPOSE") == "governed":
        cfg["workflows"].append(alias("composed-" + ENGINE, ENGINE, "OPA"))
        if ENGINE == "terraform":
            for case in roles.NEGATIVE:
                cfg["workflows"].append(register_pipeline(roles.pipeline(case, "role-" + case, RUNNER)))
    install(cfg)
    for m in yaml.safe_load_all((ROOT / "tests/e2e/services.yaml").read_text()):
        if m["metadata"]["name"] == "artifact-store":
            m["metadata"]["namespace"] = EXEC
            if m["kind"] == "Deployment":
                m["spec"]["template"]["spec"]["containers"][0]["image"] = "parity-artifacts:" + LAB
            apply(m)
    k("-n", EXEC, "rollout", "status", "deployment/artifact-store", "--timeout=120s")
    assert len([x for x in get("crd")["items"] if x["spec"]["group"] == "iacstack.io"]) == 7
    print("Tekton-only, 7 CRDs, no Argo, reference", REF, RUNNER)


def ns(*cmd, fail=True):
    return k("-n", NS, *cmd, fail=fail).stdout.strip()


def cm(n):
    raw = k("-n", TARGET, "get", "cm", n, "--ignore-not-found", "-o", "json").stdout
    return json.loads(raw) if raw else {}


def data(n):
    return cm(n).get("data", {}).get("message")


def snap(n):
    m = cm(n)
    return (m.get("metadata", {}).get("uid"), m.get("metadata", {}).get("resourceVersion"), m.get("data"))


def drift(n):
    k("-n", TARGET, "patch", "cm", n, "--type=merge", "-p", '{"data":{"message":"external"}}')
    assert data(n) == "external"


def control(n, mode):
    apply(obj("ConfigMap", "test-" + n, TARGET, "v1", data=dict(mode=mode)))


def new(n, prefix="", value="baseline", **args):
    stack = yaml.safe_load((ROOT / "website/static/examples/quickstart/stack.yaml").read_text())
    stack["apiVersion"] = "iacstack.io/v1beta1"
    stack["metadata"].update(namespace=NS, name=n)
    spec = stack["spec"]
    spec["sourceRef"]["version"] = REF
    spec["workflowRef"]["name"] = prefix + ENGINE
    spec["inputs"]["message"] = value
    spec.update(args)
    apply(stack)


def done(n, after=0, expect="Verified", timeout=220):
    def closed():
        x = run(n)
        if x.get("sequence", 0) > after and x.get("closure") in ("Unknown", "Confirmed"):
            return x

    x = wait(closed, timeout)
    print(
        "terminal",
        n,
        x["sequence"],
        x.get("workflowUID"),
        x.get("reason"),
        x.get("closure"),
        x.get("trigger"),
        x.get("retryBlockedReason"),
    )
    if expect:
        assert x["reason"] == expect and x["closure"] == "Confirmed" and x["finishedAt"], x.get("reason")
    return x


def approve(n, gate=None, reject=False):
    x = gate or pending(n)
    token = review(n, x)
    cli("reject" if reject else "approve", n, "--plan-id", token)
    return x


def baseline():
    n = name("direct")
    new(n)
    x = done(n)
    assert data(n) == "baseline" and status(n)["claim"]["workflow"] == x["workflow"]
    native = get("pipelinerun", x["workflow"], EXEC)
    assert native["metadata"]["uid"] == x["workflowUID"]
    assert {c["pipelineTaskName"] for c in native["status"]["childReferences"]} == {"plan", "apply"}
    assert_steps(n, x, {"plan": "TaskRun", "apply": "TaskRun"})
    report("ASSERT", "baseline", ENGINE, "claimed_apply", "TaskRun")


def name(case):
    return "compose-" + SHORT + "-" + case + os.getenv("SUFFIX", "")


CASES = {"setup": setup, "baseline": baseline, "retry": r.ha_and_retry}
for case in ("deny", "decline", "expire", "cancel", "tamper"):
    CASES[case] = lambda case=case: r.negative(case)


def change(n, value):
    patch(n, inputs={"message": value})


def scheduled(n):
    return get("iacstack", n)["metadata"]["uid"]


def slot(n, seq=0):
    apply(obj("IaCStackReconcileRequest", n, spec=dict(stackUID=scheduled(n), sequence=seq)))


def assert_steps(n, x, expected, *, historical=False):
    # The CLI verifies controlling owners and live child UIDs for the selected
    # PipelineRun. Compare the same UIDs against the original status receipt.
    selector = ("--sequence", str(x["sequence"])) if historical else ()
    rows = cli("steps", n, "--verbose", *selector).splitlines()
    assert rows[0].split("\t") == ["STEP", "NAME", "SUCCEEDED", "NODE_ID", "TYPE"]
    children = {}
    for row in rows[1:]:
        role, _, _, uid, kind = row.split("\t")
        assert role not in children and uid and uid == x["children"][role]
        children[role] = kind
    assert children == expected


def preserve_gate(n, gate):
    before = get("iacstack", n)
    patch(n, reconciliation=dict(driftCheckInterval="1h"))
    current = get("iacstack", n)
    generation = current["metadata"]["generation"]
    assert generation > before["metadata"]["generation"]
    observed = wait(lambda: (s := status(n)).get("observedGeneration") == generation and s, 60)
    x = observed["execution"]
    assert not observed.get("claim") and x["approvalState"] == "Pending"
    assert x["approval"]["pending"] and x["approval"]["preview"]["sha256"]
    for key in ("sequence", "workflowUID", "intentHash", "children", "approval"):
        assert x[key] == gate[key]
    assert_steps(n, x, {"plan": "TaskRun", "approval": "CustomRun"})
    report("ASSERT", "governed", ENGINE, "pinned_plan", "TaskRun")
    report("ASSERT", "governed", ENGINE, "schedule_preserves_gate", "CustomRun")


def unchanged_request(n, previous):
    before = snap(n)
    req = n + "-unchanged"
    cli("run", n, "--name", req, "-o", "json")
    x = done(n, previous["sequence"], "RunSucceeded")
    receipt = wait(
        lambda: (q := get("iacstackrunrequest", req)).get("status", {}).get("phase") == "Succeeded" and q, 45
    )
    s = receipt["status"]
    assert x["sequence"] == previous["sequence"] + 1 and x["trigger"] == "RunRequest"
    assert x["runRequest"]["uid"] == receipt["metadata"]["uid"]
    assert s["reason"] == x["requestResultReason"] == "NoChanges"
    assert s["sequence"] == x["sequence"] and s["workflow"]["uid"] == x["workflowUID"]
    assert s["intentHash"] == x["intentHash"]

    def converged():
        current = status(n)
        assert current["execution"]["workflowUID"] == x["workflowUID"] and not current.get("claim")
        return any(c["type"] == "Ready" and c["status"] == "True" for c in current["conditions"])

    wait(converged, 45)
    assert snap(n) == before
    assert_steps(n, x, {"plan": "TaskRun"})
    report("ASSERT", "governed", ENGINE, "unchanged_request", "TaskRun")
    return x


def retained(n, gate, request):
    history = json.loads(cli("history", n, "-o", "json"))
    assert history["stackUID"] == scheduled(n) and history["namespace"] == NS
    assert history["engine"] == "tekton" and history["executionNamespace"] == EXEC
    assert history["latestSequence"] == request["sequence"] + 1
    rows = [row for row in history["items"] if row["sequence"] == request["sequence"]]
    (row,) = rows
    assert row["uid"] == request["workflowUID"] and row["nativeState"] == "Succeeded"
    assert row["runRequest"]["uid"] == request["runRequest"]["uid"]
    selected = json.loads(cli("status", n, "--sequence", str(request["sequence"]), "-o", "json"))
    assert selected == history | {"items": rows}
    assert_steps(n, gate, {"plan": "TaskRun", "approval": "CustomRun", "apply": "TaskRun"}, historical=True)
    report("ASSERT", "governed", ENGINE, "retained_request", "PipelineRun")
    report("ASSERT", "governed", ENGINE, "historical_steps", "CustomRun")


def governed():
    n = name("policy")
    new(n, "composed-")
    x = done(n)
    assert data(n) == "baseline"
    assert_composed(n, x, False)
    change(n, "review-me")
    g = pending(n, x["workflowUID"])
    assert "update" in cli("plan", n)
    preserve_gate(n, g)
    approve(n, g)
    approved = done(n, x["sequence"])
    assert data(n) == "review-me" and approved["workflowUID"] == g["workflowUID"]
    assert_composed(n, approved, True)
    request = unchanged_request(n, approved)
    slot(n, 1)
    x = done(n, request["sequence"], "NoChanges")
    assert x["trigger"] == "OnDemand" and x["sequence"] == request["sequence"] + 1
    report("ASSERT", "governed", ENGINE, "no_redundant_gitops", "PipelineRun")
    retained(n, approved, request)
    patch(n, reconciliation=dict(driftCheckInterval="25s"))
    x = done(n, x["sequence"], "NoChanges")
    assert x["trigger"] == "DriftCheck"
    drift(n)
    g = pending(n, x["workflowUID"])
    assert g["trigger"] == "DriftCheck" and data(n) == "external"
    approve(n, g)
    x = done(n, x["sequence"])
    assert data(n) == "review-me"
    patch(n, reconciliation=None, inputs={"message": "deny-me"})
    y = done(n, x["sequence"], None)
    assert y["result"] == "ReconcileBlocked" and data(n) == "review-me" and not status(n).get("claim")
    if ENGINE == "terraform":
        for case in roles.NEGATIVE:
            roles.exercise(case, "role-" + case)
            report("ASSERT", "governed", ENGINE, "day2_" + case.replace("-", "_"), "PipelineRun")


def assert_composed(n, x, human):
    native = get("pipelinerun", x["workflow"], EXEC)
    assert native["metadata"]["uid"] == x["workflowUID"]
    tasks = roles.children(native)
    expected = {"plan", "apply"} | ({"approval"} if human else set())
    assert set(tasks) == expected
    assert x["children"] == {role: task["metadata"]["uid"] for role, task in tasks.items()}
    refs = [c["pipelineTaskName"] for c in native["status"]["childReferences"]]
    for task in ("save-plan", "scan", "count", "inspect-target", "notify", "write"):
        assert refs.count(task) == 1
    assert [s["name"] for s in tasks["apply"]["status"]["steps"]] == ["main", "verify-target"]
    plan = roles.named(tasks["plan"]["status"]["results"])
    assert plan["decision"] == ("RequireApproval" if human else "Allow")
    assert plan["plan-id"] == roles.named(tasks["apply"]["spec"]["params"])["plan-id"]
    receipt = status(n)["claim"]
    assert receipt["workflowUID"] == x["workflowUID"] and receipt["authorization"] == plan["plan-id"]
    assert receipt["uid"] == get("iacstackclaim", "claim-" + x["workflow"])["metadata"]["uid"]
    if human:
        assert roles.named(tasks["approval"]["status"]["results"])["decision"] == "Approve"
        assert x["acceptedApproval"]["reviewDigest"] == json.loads(plan["signal"])["reviewDigest"]
    report("ASSERT", "governed", ENGINE, "composed_approved" if human else "composed_allow", "TaskRun")


def independent():
    n = name("ind")
    new(n, reconciliation=dict(driftCheckInterval="15s"))
    x = done(n)
    uid = snap(n)[0]
    drift(n)
    x = done(n, x["sequence"])
    assert x["trigger"] == "DriftCheck" and data(n) == "baseline"
    patch(n, reconciliation=None, inputs={"message": "updated"})
    y = done(n, x["sequence"])
    assert (
        data(n) == "updated" and snap(n)[0] == uid and status(n)["claim"]["workflowUID"] == y["workflowUID"]
    )


def ondemand():
    n = name("ops")
    new(
        n,
        "policy-",
        reconciliation=dict(mode="OnDemand"),
        allowedOverrides=dict(message=dict(enum=["baseline", "review-me", "deny-me"])),
    )
    time.sleep(3)
    assert not run(n)
    last = 0
    prior = None
    for index, (value, phase, action) in enumerate(
        [
            ("baseline", "Succeeded", ""),
            ("deny-me", "Blocked", ""),
            ("review-me", "Blocked", "reject"),
            ("review-me", "Succeeded", "approve"),
            ("review-me", "Succeeded", ""),
            ("baseline", "Succeeded", ""),
        ]
    ):
        req = n + "-" + str(index)
        before = snap(n)
        argv = ("run", n, "--name", req, "--input", "message=" + value, "-o", "json")
        cli(*argv)
        initial = get("iacstackrunrequest", req)
        cli(*argv)
        assert get("iacstackrunrequest", req)["metadata"]["uid"] == initial["metadata"]["uid"]
        if action:
            g = wait(
                lambda: (x := run(n)).get("sequence", 0) > last
                and x.get("approvalState") == "Pending"
                and x.get("approval", {}).get("pending")
                and x
            )
            record = g["approval"]["recordName"]
            if prior:
                bad = obj("IaCStackApproval", record, spec=prior)
                assert prior["workflowUID"] != g["workflowUID"]
                k("create", "-f", "-", data=json.dumps(bad))
                wait(lambda: run(n).get("approvalState") == "InvalidDecision", 45)
                assert snap(n) == before and not status(n).get("claim")
                ns("delete", "iacstackapproval", record)
                wait(lambda: run(n).get("approvalState") == "Pending", 45)
            approve(n, g, reject=action == "reject")
            prior = get("iacstackapproval", record)["spec"]
        x = done(n, last, None)
        last = x["sequence"]
        receipt = wait(
            lambda: (s := get("iacstackrunrequest", req).get("status", {})).get("phase") == phase and s, 20
        )
        assert receipt["workflow"]["uid"] == x["workflowUID"] and receipt["intentHash"] == x["intentHash"]
        if phase == "Blocked" or index == 4:
            assert snap(n) == before and not status(n).get("claim")
        else:
            assert data(n) == value and status(n)["claim"]["workflowUID"] == x["workflowUID"]
    change(n, "changed")
    time.sleep(5)
    assert run(n)["sequence"] == last and data(n) == "baseline"


def impact():
    n, child = name("source"), name("consumer")
    new(n)
    first = done(n)
    new(child, dependsOn=[dict(name=n, checkOnOutputChange=True)])
    original = done(child)
    before = snap(child)
    assert [(d["name"], d["depth"]) for d in json.loads(cli("impact", n, "-o", "json"))["descendants"]] == [
        (child, 1)
    ]
    change(n, "contract-v2")
    y = done(n, first["sequence"])

    def check():
        for q in get("iacstackcheckrequests")["items"]:
            if q["spec"].get("upstream", {}).get("workflowUID") == y["workflowUID"]:
                if q.get("status", {}).get("phase") in ("Succeeded", "Failed", "Blocked", "Rejected"):
                    return q

    q = wait(check, 110)
    assert q["status"]["reason"] == "ChangesDetected" and q["spec"]["stackRef"]["uid"] == scheduled(child)
    assert q["spec"]["upstream"]["sha256"] == hashlib.sha256(b"contract-v2").hexdigest()
    receipt = json.loads(cli("check", child, "--name", child + "-manual", "-o", "json"))["receipt"]
    s = wait(
        lambda: (z := get("iacstackcheckrequest", receipt["name"]).get("status", {})).get("phase")
        == "Succeeded"
        and z
    )
    assert s["reason"] == "NoChanges" and s["engine"] == "tekton"
    pr = get("pipelinerun", s["workflow"], EXEC)
    (tr,) = pr["status"]["childReferences"]
    assert tr["pipelineTaskName"] == "check" and tr["kind"] == "TaskRun"
    pod = get("pod", get("taskrun", tr["name"], EXEC)["status"]["podName"], EXEC)
    assert pod["spec"]["automountServiceAccountToken"] is False and snap(child) == before
    assert run(child)["workflowUID"] == original["workflowUID"]
    report("ASSERT", "impact", ENGINE, "read_only_check", "TaskRun")


def s3():
    n = name("s3")

    def api(*cmd, fail=True):
        return k(
            "-n",
            EXEC,
            "exec",
            "deployment/artifact-store",
            "--",
            "python",
            "-c",
            'import boto3,sys,json; client=boto3.client("s3",endpoint_url="http://127.0.0.1:9000",'
            'region_name="us-east-1",aws_access_key_id="local",aws_secret_access_key="local");'
            'f=getattr(client,sys.argv[1]);print(f(Bucket="parity-state", **json.loads(sys.argv[2])).get("VersionId",""))',
            *cmd,
            fail=fail,
        ).stdout.strip()

    api("create_bucket", "{}", fail=False)
    api("put_bucket_versioning", '{"VersioningConfiguration":{"Status":"Enabled"}}')
    new(n, "s3-")
    x = done(n)

    def version():
        return api("head_object", json.dumps(dict(Key="state/" + n + "/terraform.tfstate")))

    v1 = version()
    assert v1 and v1 != "null"
    change(n, "review-me")
    g = pending(n, x["workflowUID"])
    assert version() == v1
    approve(n, g)
    done(n, x["sequence"])
    assert version() != v1 and data(n) == "review-me"
    assert status(n)["resolvedSource"]["binding"].startswith("s3:")


CASES.update(
    {
        "governed": governed,
        "independent": independent,
        "ondemand-governance": ondemand,
        "impact": impact,
        "s3-state": s3,
    }
)


def ready_claim(n):
    return wait(lambda: status(n).get("claim", {}).get("workflowUID"), 150)


def restore(n):
    if cm("test-" + n):
        control(n, "run")


def concurrency():
    names = [name("parallel-x" + str(i)) for i in range(3)]
    try:
        for n in names:
            control(n, "claimed")
            new(n)
        ids = {n: ready_claim(n) for n in names}
        assert len(set(ids.values())) == 3
        # status.claim can become visible before the runner reads the receipt.
        # Editing the generation during that interval correctly rejects the claim.
        # Exercise supersession only after all three runners reach the apply hold.
        def held(n):
            current = run(n)
            assert current.get("workflowUID") == ids[n]
            pod = current["workflow"] + "-apply-pod"
            logs = k("-n", EXEC, "logs", pod, "-c", "step-main", fail=False)
            return logs.returncode == 0 and "FIXTURE_claimed" in logs.stdout

        for n in names:
            wait(lambda: held(n), 90)
        report("ASSERT", "concurrency", ENGINE, "three_runners_held", "TaskRun")
        for value in ("a", "b", "latest"):
            change(names[0], value)
            assert run(names[0])["workflowUID"] == ids[names[0]]
        assert all(data(n) is None for n in names)
    finally:
        for n in names:
            restore(n)
    for idx, n in enumerate(names):
        x = done(n, int(idx == 0))
        assert x["sequence"] == (2 if idx == 0 else 1)
        assert data(n) == ("latest" if idx == 0 else "baseline")


def approvals():
    n = name("old")
    new(n, "review-")
    g = pending(n)
    change(n, "fresh")
    fresh = pending(n, g["workflowUID"])
    cli("approve", n, "--plan-id", g["approval"]["planID"], reject=True)
    approve(n, fresh, True)
    x = done(n, 1, None)
    assert x["result"] == "ReconcileBlocked" and not data(n) and not status(n).get("claim")


def changed():
    n = name("changed")
    new(n, "policy-")
    x = done(n)
    change(n, "review-me")
    g = pending(n, x["workflowUID"])
    drift(n)
    approve(n, g)
    y = done(n, x["sequence"], "ExecutionFailed")
    # Terminal closure and the retry projection are persisted separately.
    # Only the former active marker is transient. Any replacement attempt,
    # unexpected claim or definitive denial must fail the test.
    def retry_projection():
        view = status(n)
        current = view["execution"]
        assert (current["workflowUID"], current["sequence"]) == (y["workflowUID"], y["sequence"])
        assert current["reason"] == "ExecutionFailed" and current["closure"] == "Confirmed"
        assert not view.get("claim")
        if current.get("retryBlockedReason") != "ExecutionActive":
            return current

    observed = wait(retry_projection, 45)
    assert observed["retryEligible"] and data(n) == "external"
    report("ASSERT", "changed-target", ENGINE, "same_unclaimed_retry", "TaskRun")
    assert "TARGET_CHANGED" in cli("logs", n, "--step", "apply")


def dependencies():
    p, n = name("parent"), name("child")
    new(p, "policy-")
    done(p)
    new(n, "review-", dependsOn=[dict(name=p)])
    g = pending(n)
    change(p, "deny-me")
    x = done(n, expect=None)
    assert x["workflowUID"] == g["workflowUID"] and x["reason"] == "Cancelled" and not data(n)
    change(p, "baseline")
    y = pending(n, g["workflowUID"])
    assert y["trigger"] == "DependencyReady"
    approve(n, y)
    done(n, x["sequence"])
    assert data(n) == "baseline"


def destroy():
    a, b, c = (name(s) for s in ("retain", "destroy", "retire"))
    new(a)
    new(b, "review-", lifecycle=dict(deletionPolicy="Destroy"))
    new(c, "review-")
    done(a)
    for n in (b, c):
        approve(n)
        done(n)
    ns("delete", "iacstack", a, "--timeout=90s")
    assert data(a) == "baseline"
    old = run(c)["workflowUID"]
    patch(c, lifecycle=dict(destroy=True))
    g = pending(c, old)
    approve(c, g)
    x = done(c, 1, None)
    assert x["result"] == "Destroyed" and not data(c)
    uid = run(b)["workflowUID"]
    ns("delete", "iacstack", b, "--wait=false")
    g = pending(b, uid)
    approve(b, g, True)
    x = done(b, 1, None)
    assert get("iacstack", b)["metadata"]["finalizers"] and data(b) == "baseline"
    ns("annotate", "iacstack", b, "iacstack.io/retry-execution=" + x["workflow"])
    approve(b, pending(b, x["workflowUID"]))
    wait(lambda: not ns("get", "iacstack", b, "--ignore-not-found"))
    assert not cm(b)


def suspended():
    n = name("suspend")
    new(n, "review-", lifecycle=dict(deletionPolicy="Destroy"))
    approve(n)
    x = done(n)
    patch(n, suspend=True)
    ns("delete", "iacstack", n, "--wait=false")
    intent = wait(lambda: status(n).get("deletionIntent"), 60)
    patch(n, suspend=False, inputs={"message": "other"})
    wait(lambda: any(c.get("reason") == "InvalidIntent" for c in status(n)["conditions"]), 45)
    assert status(n)["deletionIntent"] == intent and data(n) == "baseline"
    change(n, "baseline")
    approve(n, pending(n, x["workflowUID"]))
    wait(lambda: not ns("get", "iacstack", n, "--ignore-not-found"))
    assert not data(n)


def partial():
    n = name("partial")
    second = n + "-second"
    apply(obj("ConfigMap", second, TARGET, "v1", data={"owner": "blocker"}))
    before = snap(second)
    new(n, value="partial")
    x = done(n, expect=None)
    assert data(n) == "partial" and snap(second) == before
    uid = snap(n)[0]
    assert x["closure"] == "Unknown" and not x["retryEligible"] and not x.get("finishedAt")
    cli("retry", n, "--execution-uid", x["workflowUID"], reject=True)
    k("-n", TARGET, "delete", "cm", second)
    ns("annotate", "iacstack", n, "iacstack.io/revision=verified-after-inspection")
    done(n, x["sequence"])
    assert snap(n)[0] == uid and cm(second)["data"]["owner"] == "fixture"


def brownfield():
    n = name("legacy")
    script = (
        "set -eu; cd $(mktemp -d); cp /runner/source/website/static/examples/quickstart/module/main.tf .; "
        "export TF_VAR_stack_name="
        + n
        + " TF_VAR_message=baseline; "
        + ENGINE
        + " init -backend-config=secret_suffix="
        + n
        + "; "
        + ENGINE
        + " apply -auto-approve"
    )
    job = obj(
        "Job",
        n,
        EXEC,
        "batch/v1",
        spec=dict(
            backoffLimit=0,
            template=dict(
                spec=dict(
                    serviceAccountName="iacstack-runner",
                    restartPolicy="Never",
                    containers=[dict(name="legacy", image=RUNNER, command=["bash", "-c", script])],
                )
            ),
        ),
    )
    apply(job)
    k("-n", EXEC, "wait", "--for=condition=complete", "job/" + n, "--timeout=130s")
    before = snap(n)
    assert data(n) == "baseline"
    new(n)
    done(n, expect="NoChanges")
    assert before == snap(n) and not status(n).get("claim")


CASES.update(
    {
        "concurrency": concurrency,
        "approvals": approvals,
        "changed-target": changed,
        "dependencies": dependencies,
        "deletion": destroy,
        "suspended-deletion": suspended,
        "partial-apply": partial,
        "brownfield": brownfield,
    }
)


def retries():
    n = name("retries")
    control(n, "fail")
    new(
        n,
        reconciliation=dict(
            driftCheckInterval="45s", retryPolicy=dict(strategy="Fixed", interval="5s", maxRetries=3)
        ),
    )
    wait(lambda: any(c.get("reason") == "RetriesExhausted" for c in status(n).get("conditions", [])), 250)
    x = run(n)
    assert x["sequence"] == 4 and x["attempt"] == 3 and data(n) is None
    restart()
    time.sleep(8)
    assert run(n)["workflowUID"] == x["workflowUID"]
    control(n, "run")
    ns("annotate", "iacstack", n, "iacstack.io/retry-execution=" + x["workflow"])
    y = done(n, 4)
    assert y["trigger"] == "ManualRetry" and data(n) == "baseline"
    patch(n, suspend=True)
    assert run(n)["sequence"] == 5


def restart():
    import fcntl

    with (D / "restart.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ns("rollout", "restart", "deployment/candidate")
        ns("rollout", "status", "deployment/candidate", "--timeout=160s")


def restart_active():
    n, a = name("waiting"), name("applying")
    control(a, "claimed")
    try:
        new(a)
        new(n, "review-")
        g = pending(n)
        uid = ready_claim(a)
        restart()
        assert pending(n)["workflowUID"] == g["workflowUID"] and ready_claim(a) == uid
        assert not data(a)
    finally:
        restore(a)
    approve(n, g)
    assert done(a)["workflowUID"] == uid and done(n)["workflowUID"] == g["workflowUID"]
    assert data(n) == data(a) == "baseline"


def stale():
    n = name("stale")
    control(n, "preclaim")
    new(n, "review-")
    g = approve(n)

    def running():
        t = k("-n", EXEC, "logs", g["workflow"] + "-apply-pod", "-c", "step-main", fail=False)
        return "FIXTURE_preclaim" in t.stdout and run(n).get("authorization")

    wait(running)
    try:
        ns("scale", "deployment/candidate", "--replicas=0")
        wait(lambda: not ns("get", "pod", "-l", "app=iacstack-controller", "-o", "name"))
        change(n, "updated")
        restore(n)
        wait(
            lambda: get("pipelinerun", g["workflow"], EXEC)["status"]["conditions"][0]["status"] == "False",
            100,
        )
        assert not data(n) and not status(n).get("claim")
    finally:
        ns("scale", "deployment/candidate", "--replicas=2")
        ns("rollout", "status", "deployment/candidate", "--timeout=160s")
    y = pending(n, g["workflowUID"])
    approve(n, y)
    done(n, 1)
    assert data(n) == "updated"


def disappearance():
    n, a = name("before"), name("after")
    policy = dict(retryPolicy=dict(strategy="Fixed", interval="5s", maxRetries=1))
    new(n, "review-", reconciliation=policy)
    g = pending(n)

    def remove(wf):
        k("-n", EXEC, "delete", "pipelinerun", wf, "--cascade=foreground", "--timeout=110s")

    remove(g["workflow"])
    y = pending(n, g["workflowUID"])
    assert y["trigger"] == "Retry" and not data(n)
    approve(n, y)
    done(n, 1)
    control(a, "claimed")
    new(a, reconciliation=policy)
    uid = ready_claim(a)
    remove(run(a)["workflow"])
    x = done(a, expect=None)
    assert x["closure"] == "Unknown" and not x.get("finishedAt") and x["retryEligible"] is False
    cli("retry", a, "--execution-uid", uid, reject=True)
    restart()
    time.sleep(7)
    assert run(a)["sequence"] == 1 and not data(a)


def triggers():
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    n, b = name("slot"), name("other")
    new(n, "review-")
    new(b, suspend=True)
    approve(n)
    first = done(n)
    slot(n)
    slot(b)
    resource = "iacstackreconcilerequests"
    grant(
        NS,
        n,
        n,
        [dict(apiGroups=["iacstack.io"], resources=[resource], resourceNames=[n], verbs=["get", "patch"])],
        NS,
    )
    apply(obj("ServiceAccount", n, NS, "v1"))

    def req(target, seq):
        return k(
            "--as=system:serviceaccount:" + NS + ":" + n,
            "-n",
            NS,
            "patch",
            resource,
            target,
            "--type=merge",
            "-p",
            json.dumps(dict(spec=dict(sequence=seq))),
            fail=False,
        ).returncode

    assert req(b, 1)
    drift(n)
    assert req(n, 1) == 0
    g = pending(n, first["workflowUID"])
    assert g["trigger"] == "OnDemand" and req(n, 1) == 0 and data(n) == "external"
    restart()
    assert pending(n)["workflowUID"] == g["workflowUID"]
    approve(n, g)
    y = done(n, 1)
    assert y["sequence"] == 2 and data(n) == "baseline"
    zone = "America/Sao_Paulo"
    dt = datetime.now(ZoneInfo(zone)) + timedelta(minutes=2)
    patch(n, reconciliation=dict(driftCheckSchedule=dict(cron=dt.strftime("%M %H * * *"), timeZone=zone)))
    z = wait(lambda: (x := run(n)).get("trigger") == "DriftCheck" and x.get("finishedAt") and x, 240)
    assert z["reason"] == "NoChanges" and not status(n).get("claim")
    patch(n, suspend=True)


def capture(infra=False):
    n = name("artifact" if infra else "receipt")
    if infra:
        new(n, "review-")
    else:
        r.start(n)
    x = pending(n)
    token = review(n, x)
    wf = x["workflow"]
    label = "tekton.dev/pipelineRun=" + wf
    active = [
        p
        for p in get("pods", namespace=EXEC)["items"]
        if p["metadata"]["labels"].get("tekton.dev/pipelineRun") == wf
        and p["status"]["phase"] in ("Running", "Pending")
    ]
    assert all(p["metadata"]["name"].startswith("affinity-assistant-") for p in active)
    assert len(active) <= int(infra)

    # Older dispatchers upload terminal*.txt. Only publish bounded evidence,
    # never UIDs, plan IDs, previews, pod names or the reviewer command line.
    case = "capture-infra" if infra else "capture"
    cli("status", n)
    assert_steps(n, x, {"plan": "TaskRun", "approval": "CustomRun"})
    k("-n", EXEC, "get", "customrun,taskrun,pods", "-l", label)
    if infra:
        k("-n", EXEC, "get", "pods", "-l", "app.kubernetes.io/component=affinity-assistant")
    waiting = report("ASSERT", case, ENGINE, "no_waiting_runner", "CustomRun")
    cli("approve", n, "--plan-id", token)
    if infra:
        y = done(n)
        assert data(n) == "baseline"
    else:
        y = done(n, expect="RunSucceeded")
        assert y["requestResultReason"] == "Verified"
    assert y["workflowUID"] == x["workflowUID"] == status(n)["claim"]["workflowUID"]
    assert_steps(n, y, {"plan": "TaskRun", "approval": "CustomRun", "apply": "TaskRun"})
    cli("status", n)
    verified = report("ASSERT", case, ENGINE, "verified_apply", "TaskRun")
    (D / ("terminal-infra.txt" if infra else "terminal.txt")).write_text(
        f"{waiting}\n{verified}\n", encoding="ascii"
    )


CASES.update(
    {
        "retries": retries,
        "restart-active": restart_active,
        "approved-stale": stale,
        "disappearance": disappearance,
        "reconciliation-triggers": triggers,
        "capture": capture,
        "capture-infra": lambda: capture(True),
    }
)


def helm_values():
    return json.loads(command("helm", "get", "values", "candidate", "-n", NS, "-o", "json").stdout)


def quickstart():
    n = name("quick")
    new(n)
    x = done(n)
    assert data(n) == "baseline"
    cfg = helm_values()
    rev = json.loads(command("helm", "history", "candidate", "-n", NS, "-o", "json").stdout)[-1]["revision"]
    cfg["controller"]["workers"] = 3
    install(cfg)
    assert run(n)["workflowUID"] == x["workflowUID"]
    change(n, "new")
    y = done(n, 1)
    command("helm", "rollback", "candidate", str(rev), "-n", NS, "--wait", "--timeout", "200s")
    assert run(n)["workflowUID"] == y["workflowUID"] and data(n) == "new"
    patch(n, reconciliation=dict(driftCheckInterval="20s"))
    z = done(n, 2, "NoChanges")
    drift(n)
    assert done(n, z["sequence"])["trigger"] == "DriftCheck" and data(n) == "new"
    patch(n, suspend=True)


def multinamespace():
    sites = ["parity-a", "parity-b"]
    cfg = helm_values()
    n = name("same")
    profile = "site-" + ENGINE
    pipe = example("terraform.yaml")
    pipe["metadata"].update(name=profile)
    sa = "iacstack-runner"
    for task in pipe["spec"]["tasks"]:
        if task["name"] == "approval":
            continue
        step = task["taskSpec"]["steps"][0]
        step["image"] = RUNNER
        step["env"].append(dict(name="SITE", valueFrom=dict(fieldRef=dict(fieldPath="metadata.namespace"))))
        for var in step["env"]:
            if var["name"] == "PROFILE":
                var["value"] = ENGINE
    digests = set()
    for site in sites:
        apply(dict(apiVersion="v1", kind="Namespace", metadata=dict(name=site)))
        pipe["metadata"]["namespace"] = site
        apply(obj("ServiceAccount", sa, site, "v1"), pipe)
        grant(
            site, "local", sa, get("role", "runner")["rules"] + get("role", "targets", TARGET)["rules"], site
        )
        raw = json.dumps(get("pipeline", profile, site)["spec"], sort_keys=True, separators=(",", ":"))
        digests.add(hashlib.sha256(raw.encode()).hexdigest())
    (digest,) = digests
    cfg["workflows"] = [w for w in cfg["workflows"] if w["name"] != profile] + [
        dict(
            engine="tekton",
            name=profile,
            namespaceMode="stack",
            serviceAccountName=sa,
            contract=dict(reviewDigest=True),
            pipelineRef=dict(name=profile, sha256=digest),
        )
    ]
    cfg["controller"]["watchAllNamespaces"] = True
    install(cfg)
    for site in sites:
        stack = yaml.safe_load((ROOT / "website/static/examples/quickstart/stack.yaml").read_text())
        stack["apiVersion"] = "iacstack.io/v1beta1"
        stack["metadata"].update(namespace=site, name=n)
        spec = stack["spec"]
        spec["sourceRef"]["version"] = REF
        spec["inputs"]["message"] = site
        spec["workflowRef"]["name"] = profile
        apply(stack)
    ids = set()
    for site in sites:

        def current():
            return get("iacstack", n, site).get("status", {}).get("execution", {})

        x = wait(lambda: (y := current()).get("approval", {}).get("pending") and y)
        assert get("pipelinerun", x["workflow"], site)["metadata"]["uid"] == x["workflowUID"]
        ids.add(x["workflowUID"])
        other = next(s for s in sites if s != site)
        assert (
            k(
                "--as=system:serviceaccount:" + other + ":" + sa,
                "-n",
                site,
                "auth",
                "can-i",
                "get",
                "secrets",
                fail=False,
            ).stdout.strip()
            == "no"
        )
        k("iacstack", "approve", n, "-n", site, "--plan-id", x["approval"]["planID"])
        wait(lambda: current().get("reason") == "Verified")
        assert get("cm", n, site)["data"]["message"] == site
        ids.add(get("secret", "tfstate-default-" + n, site)["metadata"]["uid"])
    assert len(ids) == 4


def managed():
    n = name("rbac")
    new(n, "review-")
    x = pending(n)
    token = review(n, x)
    assert_steps(n, x, {"plan": "TaskRun", "approval": "CustomRun"})
    report("ASSERT", "managed-approval", ENGINE, "verified_review", "CustomRun")
    for actor in ["reader", "reviewer"]:
        apply(obj("ServiceAccount", actor, NS, "v1"))
        grant(
            NS,
            actor,
            actor,
            [dict(apiGroups=["iacstack.io"], resources=["iacstacks", "iacstackapprovals"], verbs=["get"])],
            NS,
        )
        grant(
            EXEC,
            actor,
            actor,
            [
                dict(
                    apiGroups=["tekton.dev"],
                    resources=["pipelineruns", "taskruns", "customruns"],
                    verbs=["get"],
                ),
                dict(
                    apiGroups=[""],
                    resources=["secrets"],
                    resourceNames=["review-" + x["workflow"]],
                    verbs=["get"],
                ),
            ],
            NS,
        )
    grant(
        NS,
        "approve",
        "reviewer",
        [dict(apiGroups=["iacstack.io"], resources=["iacstackapprovals"], verbs=["create"])],
        NS,
    )

    def actor(who, verb, *args, fail=True):
        return k("--as=system:serviceaccount:" + NS + ":" + who, "-n", NS, verb, *args, fail=fail)

    assert actor("reader", "auth", "can-i", "create", "iacstackapprovals", fail=False).stdout.strip() == "no"
    for role in ("reader", "reviewer"):
        assert (
            actor(
                role, "auth", "can-i", "patch", "iacstacks", "--subresource=status", fail=False
            ).stdout.strip()
            == "no"
        )
    a = x["approval"]
    spec = dict(
        stack=n,
        stackUID=scheduled(n),
        workflowUID=x["workflowUID"],
        nodeID=a["nodeID"],
        planID=token,
        decision="Approve",
        reviewDigest=a["preview"]["sha256"],
    )
    record = obj("IaCStackApproval", a["recordName"], spec=spec)

    def create(who):
        return k(
            "--as=system:serviceaccount:" + NS + ":" + who,
            "create",
            "-f",
            "-",
            data=json.dumps(record),
            fail=False,
        )

    assert "forbidden" in create("reader").stderr.lower() and not data(n)
    report("ASSERT", "managed-approval", ENGINE, "reader_denied", "CustomRun")
    result = create("reviewer")
    assert result.returncode == 0, result.stderr[:150]
    done(n)
    assert data(n) == "baseline"


def window():
    from datetime import datetime, timezone, timedelta

    n = name("window")
    cfg = helm_values()
    edge = (datetime.now(timezone.utc) + timedelta(minutes=3)).replace(second=0, microsecond=0)
    cfg["driftRemediationWindows"] = [
        dict(
            name="calendar",
            kind="allow",
            namespaces=[NS],
            cron=edge.strftime("%M %H * * *"),
            duration="10m",
            timeZone="UTC",
        )
    ]
    install(cfg)
    try:
        new(n, reconciliation=dict(driftCheckInterval="25s"))
        done(n)
        assert time.time() < edge.timestamp()
        drift(n)
        x = wait(lambda: (y := run(n)).get("nextAllowedWindow") and y, 135)
        assert x["nextAllowedWindow"] == edge.strftime("%Y-%m-%dT%H:%M:%SZ")
        assert not status(n).get("claim") and data(n) == "external"
        cli("retry", n, "--execution-uid", x["workflowUID"], reject=True)
        pods = json.loads(ns("get", "pods", "-l", "app=iacstack-controller", "-o", "json"))["items"]
        assert len(pods) == 2
        for p in pods:
            raw = k(
                "get", "--raw", f"/api/v1/namespaces/{NS}/pods/{p['metadata']['name']}:8080/proxy/metrics"
            ).stdout.splitlines()
            for key, value in [
                ("drift_monitoring_configured", 1),
                ("retry_eligible", 0),
                ("next_remediation_window_timestamp_seconds", edge.timestamp()),
                ("execution_engine", 1),
            ]:
                (sample,) = [t for t in raw if t.startswith("iacstack_" + key + "{") and f'stack="{n}"' in t]
                assert float(sample.split()[-1]) == value
                if key == "execution_engine":
                    assert 'engine="tekton"' in sample
            assert any(t.startswith("iacstack_check_requests{") and 'phase="Succeeded"' in t for t in raw)
        print("deferred", x["nextAllowedWindow"], x["workflowUID"])

        # Periodic detection continues. There may be multiple confirmed,
        # claim-free observations before the first permitted start.
        def reopened():
            current = status(n)
            observed = current.get("execution", {})
            if time.time() < edge.timestamp():
                assert not current.get("claim") and data(n) == "external"
            if observed.get("sequence", 0) <= x["sequence"] or observed.get("closure") == "Active":
                return False
            if observed.get("reason") == "WaitingForDriftRemediationWindow":
                assert observed["closure"] == "Confirmed" and not current.get("claim")
                return False
            return observed if observed.get("closure") else None

        y = wait(reopened, 275)
        print("reopened", y["sequence"], y["workflowUID"], y.get("reason"))
        assert y["closure"] == "Confirmed" and y["reason"] == "Verified"
        assert status(n)["claim"]["workflowUID"] == y["workflowUID"]
        assert time.time() >= edge.timestamp() and y["trigger"] == "DriftCheck" and data(n) == "baseline"
    finally:
        patch(n, suspend=True)
        cfg.pop("driftRemediationWindows")
        install(cfg)


CASES.update(
    {
        "quickstart": quickstart,
        "multinamespace": multinamespace,
        "managed-approval": managed,
        "window": window,
    }
)


def html_report():
    # The optional HTML report is independent of the managed text preview.
    import base64

    cfg = helm_values()
    for enabled in (False, True):
        prefix = "html-" if enabled else "plain-"
        profile = prefix + ENGINE
        pipe = example("terraform.yaml")
        pipe["metadata"].update(name=profile, namespace=EXEC)
        for task in pipe["spec"]["tasks"]:
            if task["name"] == "approval":
                continue
            step = task["taskSpec"]["steps"][0]
            step["image"] = RUNNER
            for v in step["env"]:
                if v["name"] == "PROFILE":
                    v["value"] = ENGINE
                if v["name"] == "POLICY":
                    v["value"] = "Allow"
            if task["name"] == "plan":
                step["env"].append(dict(name="REPORT_ENABLED", value=str(enabled).lower()))
                step["command"] = [
                    "bash",
                    "-ec",
                    """set -euo pipefail
python3 /runner/execute.py plan
if [[ $REPORT_ENABLED = true ]]; then
  test -s /tmp/plan.html
  kubectl -n iacstack-execution create secret generic "html-$IACSTACK_WORKFLOW_UID" --from-file=plan.html=/tmp/plan.html --dry-run=client -o json | jq '.immutable=true' | kubectl create -f -
else
  test ! -e /tmp/plan.html
fi""",
                ]
        apply(pipe)
        raw = json.dumps(get("pipeline", profile, EXEC)["spec"], sort_keys=True, separators=(",", ":"))
        cfg["workflows"] = [w for w in cfg["workflows"] if w["name"] != profile] + [
            dict(
                engine="tekton",
                name=profile,
                namespace=EXEC,
                serviceAccountName="iacstack-runner",
                contract=dict(reviewDigest=True),
                pipelineRef=dict(name=profile, sha256=hashlib.sha256(raw.encode()).hexdigest()),
            )
        ]
    install(cfg)
    marker = "private-test-value"
    for prefix in ("plain-", "html-"):
        n = name(prefix + "probe")
        new(n, prefix, marker)
        x = done(n)
        assert data(n) == marker
        text = k(
            "-n", EXEC, "get", "secret", "html-" + x["workflowUID"], "--ignore-not-found", "-o", "json"
        ).stdout
        if prefix == "plain-":
            assert not text
        else:
            report = json.loads(text)
            assert report["immutable"]
            page = base64.b64decode(report["data"]["plan.html"]).decode()
            assert page.lstrip().lower().startswith("<!doctype html>") and "</html>" in page
            assert "<h1>Plan review</h1>" in page and "<span>1 create</span>" in page
            assert "<code>kubernetes_config_map_v1.example</code>" in page and marker not in page
            print("HTML", x["workflowUID"], hashlib.sha256(page.encode()).hexdigest())


def scale():
    # Functional 12-stack sample only. No throughput comparison.
    ids = set()
    for batch in range(3):
        names = [name("scale-x" + str(i)) for i in range(batch * 4, batch * 4 + 4)]
        for n in names:
            new(n, value=n)
        for n in names:
            x = done(n)
            uid = x["workflowUID"]
            assert data(n) == n and x["sequence"] == 1 and status(n)["claim"]["workflowUID"] == uid
            assert get("pipelinerun", x["workflow"], EXEC)["metadata"]["uid"] == uid
            ids.add(uid)
    assert len(ids) == 12


def uninstall():
    def retained(n):
        return (scheduled(n), snap(n), get("secret", "tfstate-default-" + n, TARGET)["metadata"]["uid"])

    targets = {
        s["metadata"]["name"]
        for s in get("iacstack")["items"]
        if s["metadata"]["name"] in {"compose-tf-quick", "compose-ot-quick"}
    }
    assert name("quick") in targets
    before = {n: retained(n) for n in targets}
    command("helm", "uninstall", "candidate", "-n", NS, "--wait", "--timeout", "180s")
    for n, values in before.items():
        assert retained(n) == values and values[1][0]
        print("retained", n, values[0], values[1][0], values[2])
    k("get", "crd", "pipelineruns.tekton.dev")


CASES.update({"html-report": html_report, "scale": scale, "helm-uninstall": uninstall})


def main():
    global ENGINE, SHORT
    if (
        not __debug__
        or not LAB.startswith("iacstack-rfc005-007-")
        or k("config", "current-context").stdout.strip() != "kind-" + LAB
    ):
        raise SystemExit("Expected dedicated parity Kind and enabled assertions")
    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=("terraform", "tofu"), required=True)
    p.add_argument("cases", nargs="+", choices=sorted(CASES))
    args = p.parse_args()
    validate_fixture(REF, RUNNER)
    ENGINE = args.engine
    SHORT = "tf" if ENGINE == "terraform" else "ot"
    failed = []
    for case in args.cases:
        report("START", case, ENGINE, "scenario")
        t = time.monotonic()
        try:
            CASES[case]()
        except Exception:
            traceback.print_exc()
            failed.append(case)
        print("Duration", round(time.monotonic() - t, 2), flush=True)
        report("FAIL" if case in failed else "PASS", case, ENGINE, "scenario")
        if case in failed and case == "setup":
            break
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())

"""Five-stage Kind benchmark. Use a fresh, exclusive cluster per execution engine."""

import argparse
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch as envpatch
import hashlib
import base64
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
import os
import time

import yaml

import lab
from lab import (
    D,
    EXEC,
    LAB,
    NS,
    ROOT,
    RUNNER,
    TARGET,
    apply,
    cli,
    command,
    control,
    data,
    done,
    get,
    grant,
    install,
    k,
    new,
    ns,
    obj,
    pending,
    ready_claim,
    restart,
    run,
    status,
    wait,
)
from stress import percentiles, seconds

OUT = D / "benchmark"
OUT.mkdir(exist_ok=True)
STEPS = ROOT / "examples/composable-pipeline"
LOCAL = "http://artifact-store.iacstack-execution.svc.cluster.local:9000"


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def save(name, value):
    (OUT / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n")


DRIVER = "argo"


def native():
    return "pipelineruns" if DRIVER == "tekton" else "workflows"


def owner(meta):
    key = "tekton.dev/pipelineRun" if DRIVER == "tekton" else "workflows.argoproj.io/workflow"
    return meta.get("labels", {}).get(key)


def is_apply(meta):
    if DRIVER == "tekton":
        return meta.get("labels", {}).get("tekton.dev/pipelineTask") == "apply"
    return meta.get("annotations", {}).get("workflows.argoproj.io/node-name", "").endswith(".apply")


def assistant(meta):
    return (
        DRIVER == "tekton"
        and meta["name"].startswith("affinity-assistant-")
        and meta.get("labels", {}).get("app.kubernetes.io/component") == "affinity-assistant"
    )


def pipeline(engine, review, fault=False):
    if DRIVER == "tekton":
        name = ("fault-" if fault else "review-" if review else "") + engine
        alias = lab.alias(name, engine, "RequireApproval" if review else "Allow", fault=fault)
        doc = get("pipeline", name, EXEC)
        doc["metadata"] = {"name": name, "namespace": EXEC}
        save("template-" + name, doc)
        return alias
    # Real two-pod saved plan and controller claim, same workspace and
    # pinned local fixture as the native Tekton plan/apply tasks.
    doc, role, binding = yaml.safe_load_all((ROOT / "examples/tekton/argo-window.yaml").read_text())
    apply(role, binding)
    alias = lab.example("mixed.yaml")["workflows"][1]
    name = ("fault-" if fault else "review-" if review else "") + engine
    alias["name"] = alias["templateRef"]["name"] = doc["metadata"]["name"] = name
    spec = doc["spec"]
    reference = yaml.safe_load((STEPS / "manual/workflow.yaml").read_text())["spec"]
    for field in ("securityContext", "volumeClaimTemplates", "volumeClaimGC"):
        spec[field] = reference[field]
    entry, plan, mutate = spec["templates"]
    for task in (plan, mutate):
        task["container"] = dict(
            image=RUNNER,
            imagePullPolicy="IfNotPresent",
            command=["bash", "-ec"],
            volumeMounts=[dict(name="workspace", mountPath="/workspace")],
            env=[
                dict(name=key, value=value)
                for key, value in dict(
                    INTENT="{{workflow.parameters.intent}}",
                    WORKFLOW="{{workflow.name}}",
                    IACSTACK_WORKFLOW_UID="{{workflow.uid}}",
                    IAC_ENGINE=engine,
                    AUTHORIZATION_ENABLED="true",
                    PUBLISH_REVIEW="true",
                ).items()
            ],
        )
    create = """set -euo pipefail
bash /runner/scripts/validate.sh
bash /runner/scripts/plan.sh
test "$(cat /tmp/plan-exit)" = 2
cp /tmp/plan-token /workspace/token
"""
    if fault:
        hook = (ROOT / "tests/e2e/parity/interrupt.tf").read_text()
        create = create.replace(
            "bash /runner/scripts/plan.sh",
            "cat > /workspace/source/website/static/examples/quickstart/module/barrier.tf <<'TF'\n"
            + hook
            + "\nTF\nbash /runner/scripts/plan.sh",
        )
    authorize = 'iacstack authorization request --token "$(cat /workspace/token)"'
    mutate["container"]["args"] = ['export TOKEN="$(cat /workspace/token)"\nbash /runner/scripts/apply.sh']
    # As in composable-pipeline: on technical failure Argo must omit
    # the optional result or publish an empty string, never a null parameter.
    (result,) = [x for x in mutate["outputs"]["parameters"] if x["globalName"] == "execution-result"]
    result["valueFrom"]["default"] = ""
    if not review:
        plan["container"]["args"] = [create + "iacstack progress --phase Running\n" + authorize]
    else:
        from copy import deepcopy

        # Advertise the same managed approval envelope as the shipped Argo example.
        request = next(t for t in reference["templates"] if t["name"] == "approval-request")
        gate = next(t for t in reference["templates"] if t["name"] == "approval")
        gate["suspend"]["duration"] = "1h"
        plan["container"]["args"] = [
            create
            + """
iacstack progress --phase Waiting --reason ManualApproval
iacstack approval request --plan-id "$(cat /workspace/token)" --artifact plan-review-text --review-file /tmp/plan.txt --ttl 1h
"""
        ]
        plan["outputs"]["artifacts"] = [
            dict(name="plan-review-text", path="/tmp/plan.txt", archive={"none": {}})
        ]
        spec["artifactRepositoryRef"] = dict(configMap="bench-artifacts", key="s3")
        auth = plan["outputs"]["parameters"].pop()
        plan["outputs"]["parameters"].append(request["outputs"]["parameters"][0])
        alias["contract"]["reviewDigest"] = True
        alias["parameters"]["output"]["approvalRequest"] = "approval-request"
        container = deepcopy(mutate["container"])
        container["args"] = [authorize]
        spec["templates"].extend(
            [gate, dict(name="authorize", container=container, outputs=dict(parameters=[auth]))]
        )
        # Publish a typed refusal. A skipped Apply alone is inconclusive.
        refusal = deepcopy(next(t for t in reference["templates"] if t["name"] == "report-result"))
        refusal["container"]["image"] = RUNNER
        spec["templates"].append(refusal)
        approved = "{{steps.approval.outputs.parameters.approval}} == Approve"
        entry["steps"] = [
            entry["steps"][0],
            [
                dict(
                    name="approval",
                    template="approval",
                    arguments=dict(
                        parameters=[
                            dict(
                                name="iacstack-approval-request",
                                value="{{steps.plan.outputs.parameters.approval-envelope}}",
                            )
                        ]
                    ),
                )
            ],
            [
                dict(
                    name="approval-rejected",
                    template="report-result",
                    when="{{steps.approval.outputs.parameters.approval}} != Approve",
                    arguments=dict(
                        parameters=[
                            dict(name="outcome", value="Blocked"),
                            dict(name="reason", value="ApprovalRejected"),
                        ]
                    ),
                )
            ],
            [dict(name="authorize", template="authorize", when=approved)],
            [dict(name="apply", template="apply", when=approved)],
        ]
    apply(doc)
    save("template-" + name, doc)
    return alias


def setup():
    if DRIVER == "tekton":
        assert "workflows.argoproj.io" not in k("get", "crds", "-o", "name").stdout
    else:
        assert "pipelineruns.tekton.dev" not in k("get", "crds", "-o", "name").stdout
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
        for m in yaml.safe_load_all((ROOT / "tests/e2e/services.yaml").read_text()):
            if m["metadata"]["name"] == "artifact-store":
                m["metadata"]["namespace"] = EXEC
                if m["kind"] == "Deployment":
                    m["spec"]["template"]["spec"]["containers"][0]["image"] = "parity-artifacts:" + LAB
                apply(m)
        k("-n", EXEC, "rollout", "status", "deployment/artifact-store", "--timeout=120s")
        k(
            "-n",
            EXEC,
            "exec",
            "deployment/artifact-store",
            "--",
            "python",
            "-c",
            'import boto3; b=boto3.client("s3",endpoint_url="http://127.0.0.1:9000",region_name="us-east-1",'
            'aws_access_key_id="local",aws_secret_access_key="local");b.create_bucket(Bucket="iacstack-artifacts")',
        )
        apply(
            obj(
                "ConfigMap",
                "bench-artifacts",
                EXEC,
                "v1",
                data=dict(
                    s3=yaml.safe_dump(
                        {
                            "s3": dict(
                                bucket="iacstack-artifacts",
                                endpoint=LOCAL[7:],
                                insecure=True,
                                useSDKCreds=True,
                            )
                        }
                    )
                ),
            )
        )
    cfg = dict(
        defaultWorkflow="terraform",
        controller=dict(watchAllNamespaces=False),
        image=dict(repository="parity-controller", tag=LAB, pullPolicy="Never"),
        workflows=[pipeline(e, g) for e in ("terraform", "tofu") for g in (False, True)],
    )
    install(cfg)
    save(
        "profile",
        dict(
            engine=DRIVER,
            candidate=os.environ["CANDIDATE"],
            runner=RUNNER,
            reference=lab.REF,
            definitions={
                w["name"]: len(
                    yaml.safe_dump(
                        json.loads((OUT / ("template-" + w["name"] + ".json")).read_text())
                    ).splitlines()
                )
                for w in cfg["workflows"]
            },
            started=utc(),
            workers=4,
            replicas=2,
        ),
    )


def create(name, review=False):
    lab.ENGINE = "terraform" if int(name.rsplit("-x", 1)[-1]) % 2 == 0 else "tofu"
    new(name, "review-" if review else "", name)


def state_items(names):
    result = {}
    secrets = get("secrets", namespace=TARGET)["items"]
    for s in secrets:
        key = s["metadata"]["name"]
        if not key.startswith("tfstate-default-"):
            continue
        n = key.removeprefix("tfstate-default-")
        if n not in names:
            continue
        payload = base64.b64decode(s["data"]["tfstate"])
        if payload.startswith(b"\x1f\x8b"):
            payload = gzip.decompress(payload)
        doc = json.loads(payload)
        (item,) = [r for r in doc["resources"] if r["name"] == "example"]
        attrs = item["instances"][0]["attributes"]
        assert attrs["metadata"][0]["name"] == n
        result[n] = dict(
            lineage=doc["lineage"],
            serial=doc["serial"],
            message=attrs["data"]["message"],
            uid=s["metadata"]["uid"],
            target=attrs["metadata"][0].get("uid"),
        )
    return result


def verify(names):
    states = state_items(names)
    cms = {c["metadata"]["name"]: c for c in get("cm", namespace=TARGET)["items"]}
    assert len(states) == len(set(r["lineage"] for r in states.values())) == len(names)
    for n in names:
        assert states[n]["message"] == cms[n]["data"]["message"] == n
        if states[n]["target"]:
            assert states[n]["target"] == cms[n]["metadata"]["uid"]
    return states


def smoke():
    names = ["compose-smoke-x0", "compose-smoke-x1"]
    for n in names:
        create(n)
    for n in names:
        done(n)
    gate = "compose-smoke-x2"
    create(gate, True)
    x = pending(gate)
    with review_access():
        inspect_gate(gate, "warmup")
        cli("approve", gate, "--plan-id", x["approval"]["planID"])
    assert done(gate)["workflowUID"] == x["workflowUID"]
    save("smoke", verify(names + [gate]))
    if DRIVER == "argo":
        wait(lambda: not items(EXEC, "pvc"), 120)
    else:
        wait(lambda: not any(assistant(p["metadata"]) for p in items(EXEC, "pods")), 120)
        # Tekton retains the PVC with its PipelineRun. Count this in object and disk reports.
        assert len(items(EXEC, "pvc")) == 3


def items(nsname, kind):
    return get(kind, namespace=nsname)["items"]


def sample(stage):
    node = LAB + "-control-plane"
    snap = json.loads(k("get", "--raw", f"/api/v1/nodes/{node}/proxy/stats/summary").stdout)
    groups = defaultdict(list)
    for p in snap["pods"]:
        ref = p["podRef"]
        nsname = ref["namespace"]
        key = ref["name"]
        if nsname == NS:
            category = "controller"
        elif nsname == EXEC:
            category = (
                "engine"
                if key.startswith("argo-workflows-")
                else "store"
                if key.startswith("artifact-store-")
                else "assistant"
                if key.startswith("affinity-assistant-")
                else "runner"
            )
        elif nsname == "tekton-pipelines":
            category = "engine"
        else:
            continue
        groups[category].append(p)

    def totals(pods):
        def total(field, key, scale):
            vals = [p.get(field, {}).get(key) for p in pods]
            return round(sum(vals) / scale, 2) if vals and None not in vals else None

        return dict(
            count=len(pods),
            cpu_m=total("cpu", "usageNanoCores", 1e6),
            working_set_mib=total("memory", "workingSetBytes", 1048576),
        )

    report = {key: totals(group) for key, group in groups.items()}
    report["node"] = totals([snap["node"]])
    report.update(stage=stage, at=utc())
    with (OUT / "samples.jsonl").open("a") as f:
        print(json.dumps(report), file=f)


def snapshot(stage):
    pods = items(EXEC, "pods")
    save(
        stage + "-objects",
        dict(
            stacks=len(items(NS, "iacstack")),
            controllerPods=len(items(NS, "pod")),
            **{native(): len(items(EXEC, native()))},
            **(
                {
                    "taskruns": len(items(EXEC, "taskruns")),
                    "customruns": len(items(EXEC, "customruns")),
                    "executionSecrets": len(items(EXEC, "secrets")),
                }
                if DRIVER == "tekton"
                else {}
            ),
            assistants=sum(
                assistant(p["metadata"]) for p in pods if p["status"]["phase"] in ("Running", "Pending")
            ),
            claimReceipts=len(items(NS, "iacstackclaims")),
            approvals=len(items(NS, "iacstackapprovals")),
            pvc=len(items(EXEC, "pvc")),
            services=len(items(EXEC, "svc")),
            secrets=len(items(TARGET, "secret")),
            targets=len(items(TARGET, "cm")),
            podPhase=Counter(p["status"]["phase"] for p in pods),
        ),
    )
    for i in range(7):
        sample(stage)
        if i < 6:
            time.sleep(5)


def batch(count, inflight, review=False):
    prefix = "compose-hold-x" if review else "compose-burst-x"
    category = "holding" if review else "performance"
    names = [prefix + str(i) for i in range(count)]
    assert not set(names).intersection(s["metadata"]["name"] for s in items(NS, "iacstack"))
    started = utc()
    begin = time.monotonic()
    sent = {}
    settled = {}
    workload = defaultdict(set)
    samples = []
    next_metrics = begin
    rows = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        while len(settled) < count:
            assert time.monotonic() - begin < 2700, "Stage exceeded 45 minutes"
            available = inflight - (len(sent) - len(settled))
            outgoing = names[len(sent) : len(sent) + available]
            if outgoing:

                def submit(n):
                    # Use an explicit binary per object. Never mutate global engine settings in threads.
                    manifest = yaml.safe_load(
                        (ROOT / "website/static/examples/quickstart/stack.yaml").read_text()
                    )
                    manifest["apiVersion"] = "iacstack.io/v1beta1"
                    manifest["metadata"].update(namespace=NS, name=n)
                    binary = "terraform" if int(n.rsplit("-x", 1)[-1]) % 2 == 0 else "tofu"
                    manifest["spec"].update(
                        workflowRef={"name": ("review-" if review else "") + binary}, inputs={"message": n}
                    )
                    manifest["spec"]["sourceRef"]["version"] = lab.REF
                    at = utc()
                    k("create", "-f", "-", data=json.dumps(manifest))
                    return (n, at)

                sent.update(pool.map(submit, outgoing))
            stacks = {
                i["metadata"]["name"]: i for i in items(NS, "iacstack") if i["metadata"]["name"] in sent
            }
            seen = Counter()
            pods = items(EXEC, "pods")
            owners = {}
            for n, stack in stacks.items():
                st = stack.get("status", {})
                x = st.get("execution", {})
                if not x:
                    continue
                uid = x.get("workflowUID")
                if uid:
                    workload[n].add(uid)
                    owners[x["workflow"]] = n
                finished = x.get("finishedAt")
                gate = x.get("approvalState") == "Pending" and x.get("approval", {}).get("pending")
                if finished or (review and gate):
                    if n not in settled:
                        settled[n] = utc()
                        rows[n] = dict(
                            name=n,
                            engine=stack["spec"]["workflowRef"]["name"],
                            stackUID=stack["metadata"]["uid"],
                            uid=uid,
                            workflow=x["workflow"],
                            attempt=x["attempt"],
                            sequence=x["sequence"],
                            reason=x.get("reason"),
                            result=x.get("result"),
                            claim=st.get("claim", {}).get("workflowUID"),
                            accepted=st.get("claim", {}).get("acceptedAt"),
                            created=stack["metadata"]["creationTimestamp"],
                            scheduled=x.get("scheduledAt"),
                            observed=settled[n],
                            submitted=sent[n],
                            finished=finished,
                            ready_s=seconds(sent[n], settled[n]),
                            backlog_s=seconds(started, sent[n]),
                        )
                        save(category + "-rows", list(rows.values()))
                else:
                    seen["executing"] += 1
                    if st.get("claim", {}).get("workflowUID") == uid and uid:
                        seen["claimed"] += 1
            for pod in pods:
                meta = pod["metadata"]
                if owner(meta) not in owners or assistant(meta):
                    continue
                phase = pod["status"]["phase"]
                if phase in ("Running", "Pending"):
                    seen[phase] += 1
                    if phase == "Running" and is_apply(meta):
                        seen["apply_pods"] += 1
            samples.append(
                dict(at=utc(), admitted=len(sent), settled=len(settled), backlog=count - len(sent), **seen)
            )
            if time.monotonic() >= next_metrics:
                sample(category)
                next_metrics = time.monotonic() + 10
                print(
                    category,
                    len(settled),
                    "/",
                    count,
                    "in progress",
                    len(sent) - len(settled),
                    dict(seen),
                    flush=True,
                )
            if not outgoing and len(settled) < count:
                time.sleep(2)
    elapsed = time.monotonic() - begin
    flows = items(EXEC, native())
    actual = defaultdict(list)
    for flow in flows:
        key = flow["metadata"].get("labels", {}).get("iacstack.io/stack-name")
        if DRIVER == "tekton":
            key = flow["metadata"]["annotations"]["iacstack.io/stack"]
        if key in sent:
            actual[key].append(flow)
    save(category + "-samples", samples)
    assert len(actual) == count and all(len(actual[n]) == len(workload[n]) == 1 for n in names), (
        "missing or duplicate workflow"
    )
    for n, row in rows.items():
        flow = actual[n][0]
        assert row["uid"] == flow["metadata"]["uid"]
        stat = flow["status"]
        if DRIVER == "tekton":
            assert row["stackUID"] == flow["metadata"]["annotations"]["iacstack.io/uid"]
            assert flow["metadata"]["annotations"]["iacstack.io/namespace"] == NS
            start, finish = stat["startTime"], stat.get("completionTime")
            nodes = sum(
                c["kind"] == "TaskRun" and c["pipelineTaskName"] == "apply" for c in stat["childReferences"]
            )
        else:
            assert row["stackUID"] == flow["metadata"]["labels"]["iacstack.io/stack-uid"]
            start, finish = stat["startedAt"], stat.get("finishedAt")
            nodes = sum(
                node.get("templateName") == "apply" and node["type"] == "Pod"
                for node in stat["nodes"].values()
            )
        row["nativeStart"], row["nativeFinish"] = start, finish
        row["applyPods"] = [
            p["metadata"]["uid"]
            for p in pods
            if owner(p["metadata"]) == row["workflow"] and is_apply(p["metadata"])
        ]
        row.update(
            queue_s=seconds(row["created"], start), execution_s=seconds(start, finish), apply_nodes=nodes
        )
    save(category + "-rows", list(rows.values()))
    durations = {
        field: percentiles([r[field] for r in rows.values()])
        for field in ("queue_s", "ready_s", "execution_s", "backlog_s")
    }
    peaks = {
        field: max(s.get(field, 0) for s in samples)
        for field in ("executing", "claimed", "Running", "Pending", "apply_pods", "backlog")
    }
    summary = dict(
        start=started,
        end=utc(),
        elapsed_s=round(elapsed, 3),
        inflight=inflight,
        count=count,
        observed_per_min=round(count * 60 / elapsed, 3),
        outcomes=Counter(r["reason"] for r in rows.values()),
        retries=sum(r["attempt"] for r in rows.values()),
        by_engine=Counter(r["engine"] for r in rows.values()),
        percentiles=durations,
        peaks=peaks,
        samples=len(samples),
    )
    assert len({r["uid"] for r in rows.values()}) == count

    def overlaps(field, end):
        events = []
        for row in rows.values():
            if row[field] and row[end]:
                assert seconds(row[field], row[end]) >= 0
                for key, delta in [(field, 1), (end, -1)]:
                    events.append(
                        (datetime.fromisoformat(row[key].replace("Z", "+00:00")), delta, row["engine"])
                    )
        active = Counter()
        peak = common = 0
        for _, delta, engine in sorted(events):
            active[engine] += delta
            peak = max(peak, sum(active.values()))
            common = max(common, min(active.values()) if len(active) > 1 else 0)
        return dict(peak=peak, both=common > 0)

    if not review:
        summary["workflows"] = overlaps("nativeStart", "nativeFinish")
        summary["claimToClosure"] = overlaps("accepted", "finished")
    save(category, summary)
    print(summary, flush=True)
    assert all(r["sequence"] == 1 and r["attempt"] == 0 for r in rows.values())
    if review:
        assert all(
            r["claim"] is None and r["finished"] is None and not r["apply_nodes"] for r in rows.values()
        )

        def active_pods():
            return [
                p
                for p in items(EXEC, "pods")
                if owner(p["metadata"]) in owners
                and not assistant(p["metadata"])
                and p["status"]["phase"] in ("Running", "Pending")
            ]

        wait(lambda: not active_pods(), 90)
        assert len(rows) == count

        def waiting_evidence():
            pending = []
            for s in items(NS, "iacstack"):
                n = s["metadata"]["name"]
                if n in rows:
                    x = s["status"]["execution"]
                    assert (
                        x["workflowUID"] == rows[n]["uid"]
                        and x["approval"]["pending"]
                        and not s["status"].get("claim")
                    )
                    pending.append(x["workflowUID"])
            result = dict(at=utc(), pending=len(set(pending)), activeRunnerPods=len(active_pods()))
            if DRIVER == "tekton":
                gates = {}
                for cr in items(EXEC, "customruns"):
                    for ref in cr["metadata"].get("ownerReferences", []):
                        if ref.get("controller") and ref["kind"] == "PipelineRun" and ref["uid"] in pending:
                            assert ref["uid"] not in gates
                            assert not cr.get("status", {}).get("completionTime")
                            gates[ref["uid"]] = cr["metadata"]["uid"]
                assert set(gates) == set(pending) and len(set(gates.values())) == count
                result["customRuns"] = gates
                result["assistants"] = sum(
                    assistant(p["metadata"])
                    for p in items(EXEC, "pods")
                    if p["status"]["phase"] in ("Running", "Pending")
                )
            return result

        checks = [waiting_evidence()]
        snapshot("wait")
        checks.append(waiting_evidence())
        save("wait-edges", checks)
        assert all(c["pending"] == count and c["activeRunnerPods"] == 0 for c in checks)
    else:
        assert all(
            r["reason"] == "Verified"
            and r["result"] == "Ready"
            and r["uid"] == r["claim"]
            and r["apply_nodes"] == 1
            for r in rows.values()
        )
        assert all(len(row["applyPods"]) == 1 for row in rows.values())
        if inflight > 1:
            assert summary["workflows"]["both"]
        save("verified-states", verify(names))
        expected = {row["uid"] for row in rows.values()}
        claims = [
            dict(
                uid=c["metadata"]["uid"],
                name=c["metadata"]["name"],
                created=c["metadata"]["creationTimestamp"],
                workflowUID=c["spec"]["workflowUID"],
            )
            for c in items(NS, "iacstackclaims")
            if c["metadata"]["name"].startswith("claim-compose-burst-")
        ]
        save("claims", claims)
        assert len(claims) == len(expected) and {c["workflowUID"] for c in claims} == expected


def resilience():
    # Unique probes and one pending gate left from the wait stage.
    gate = "compose-hold-x0"
    g = pending(gate)
    n = "compose-restart-x1"
    control(n, "claimed")
    create(n)
    uid = ready_claim(n)
    try:
        restart()
        nsname, controller = (
            ("tekton-pipelines", "deployment/tekton-pipelines-controller")
            if DRIVER == "tekton"
            else (EXEC, "deployment/argo-workflows-workflow-controller")
        )
        k("-n", nsname, "rollout", "restart", controller)
        k("-n", nsname, "rollout", "status", controller, "--timeout=180s")
        assert ready_claim(n) == uid and pending(gate)["workflowUID"] == g["workflowUID"]
        assert not data(n) and not data(gate)
    finally:
        control(n, "run")
    assert done(n)["workflowUID"] == uid
    with review_access():
        cli("approve", gate, "--plan-id", g["approval"]["planID"])
    assert done(gate)["workflowUID"] == g["workflowUID"]
    prior = verify([n, gate])
    save("after-restart", prior)
    control(n, "claimed")
    lab.change(n, "superseding")
    wait(lambda: (c := status(n).get("claim", {})).get("workflowUID") and c["workflowUID"] != uid)
    w = run(n)["workflow"]
    # Native termination after claim and before the provider call. Never replay a missing outcome.
    spec = {"status": "Cancelled"} if DRIVER == "tekton" else {"shutdown": "Terminate"}
    k("-n", EXEC, "patch", native(), w, "--type=merge", "-p", json.dumps({"spec": spec}))
    x = done(n, 1, None)
    assert x["closure"] == "Unknown" and not x["retryEligible"] and not x.get("finishedAt")
    cli("retry", n, "--execution-uid", x["workflowUID"], reject=True)
    assert verify([n, gate]) == prior
    save("after-termination", dict(uid=x["workflowUID"], reason=x["reason"], closure=x["closure"]))
    failure_probe()
    interrupt()


def failure_probe():
    failure = "compose-failure-x0"
    control(failure, "fail")
    create(failure)
    y = done(failure, expect=None)
    assert y["closure"] == "Confirmed" and not status(failure).get("claim") and not data(failure)
    control(failure, "run")
    if y["retryEligible"]:
        cli("retry", failure, "--execution-uid", y["workflowUID"])
    else:
        # Unresolved source before plan. Only the established administrative path is available.
        cli("retry", failure, "--execution-uid", y["workflowUID"], reject=True)
        ns("annotate", "iacstack", failure, "iacstack.io/retry-execution=" + y["workflow"])
    recovered = done(failure, 1)
    assert recovered["sequence"] == 2 and recovered["workflowUID"] != y["workflowUID"]
    save(
        "after-failure",
        dict(
            reason=y["reason"],
            blocked=y.get("retryBlockedReason"),
            retry=recovered["trigger"],
            state=verify([failure]),
        ),
    )


def interrupt():
    # Controlled provider interruption in a separate workflow, after a live write.
    cfg = lab.helm_values()
    alias = pipeline("terraform", False, True)
    cfg["workflows"] = [a for a in cfg["workflows"] if a["name"] != alias["name"]] + [alias]
    install(cfg)
    n = "compose-fault-x0"
    lab.ENGINE = "terraform"
    new(n, "fault-", n)
    stable = done(n)
    before = verify([n])[n]
    lab.change(n, "interrupt-middle")

    def barrier():
        x = run(n)
        if x.get("sequence", 0) <= stable["sequence"] or data(n) != "interrupt-middle":
            return
        flow = get(native(), x["workflow"], EXEC)
        assert flow["metadata"]["uid"] == x["workflowUID"] == status(n)["claim"]["workflowUID"]
        kind, parent = "Workflow", x["workflowUID"]
        if DRIVER == "tekton":
            (child,) = [
                r
                for r in flow["status"]["childReferences"]
                if r["pipelineTaskName"] == "apply" and r["kind"] == "TaskRun"
            ]
            task = get("taskrun", child["name"], EXEC)
            assert any(
                ref.get("controller") and ref["uid"] == parent and ref["kind"] == "PipelineRun"
                for ref in task["metadata"]["ownerReferences"]
            )
            kind, parent = "TaskRun", task["metadata"]["uid"]
        matches = [
            pod
            for pod in items(EXEC, "pods")
            if pod["status"]["phase"] == "Running"
            and is_apply(pod["metadata"])
            and any(
                ref["uid"] == parent and ref["kind"] == kind and ref.get("controller")
                for ref in pod["metadata"].get("ownerReferences", [])
            )
        ]
        if matches:
            (pod,) = matches
            return pod["metadata"]["name"]

    pod = wait(barrier, 150)

    def execute(*cmd, fail=True):
        return k(
            "-n",
            EXEC,
            "exec",
            pod,
            "-c",
            "step-main" if DRIVER == "tekton" else "main",
            "--",
            *cmd,
            fail=fail,
        )

    wait(lambda: execute("test", "-e", "/tmp/apply-barrier", fail=False).returncode == 0, 25)

    def leases():
        return [
            a
            for a in items(TARGET, "leases")
            if n in a["metadata"]["name"] and a["spec"].get("holderIdentity")
        ]

    assert len(leases()) == 1
    execute(
        "python3",
        "-c",
        """from pathlib import Path
import signal,os
matches=[int(p.name) for p in Path('/proc').glob('[0-9]*')
         if (p/'comm').read_text().strip()=='terraform' and
         (p/'cmdline').read_bytes().split(bytes([0]))[1:2]==[b'apply']]
pid,=matches
os.kill(pid,signal.SIGINT)
""",
    )
    x = done(n, 1, None)
    assert x["reason"] == "OutcomeUncertain" and x["closure"] == "Unknown" and not x["retryEligible"]
    cli("retry", n, "--execution-uid", x["workflowUID"], reject=True)
    assert not leases()
    during = state_items([n])[n]
    assert before["lineage"] == during["lineage"] and before["target"] == during["target"]
    assert during["message"] == data(n) == "interrupt-middle" and before["serial"] < during["serial"]
    lab.change(n, n)
    y = done(n, 2)
    after = verify([n])[n]
    assert after["lineage"] == before["lineage"] and after["target"] == before["target"]
    assert after["serial"] > during["serial"] and not leases() and y["sequence"] == 3
    save(
        "provider-interruption",
        dict(
            before=before,
            during=during,
            after=after,
            reason=x["reason"],
            uid=x["workflowUID"],
            recovery=y["workflowUID"],
            lockDuring=True,
            lockAfter=False,
        ),
    )


def main():
    p = argparse.ArgumentParser()
    global DRIVER
    p.add_argument("--execution-engine", choices=["argo", "tekton"], default="argo")
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--in-flight", type=int, default=5)
    p.add_argument("--waiting", type=int, default=30)
    p.add_argument(
        "stage",
        nargs="+",
        choices=["setup", "functional", "idle", "performance", "waiting", "resilience", "operations"],
    )
    args = p.parse_args()
    DRIVER = args.execution_engine
    if (
        not __debug__
        or not LAB.startswith("iacstack-rfc005-007-")
        or k("config", "current-context").stdout.strip() != "kind-" + LAB
    ):
        raise SystemExit("Expected disposable Kind")
    assert (
        2 <= args.count <= 100
        and args.count % 2 == 0
        and 1 <= args.in_flight <= 8
        and 2 <= args.waiting <= 30
    )
    for stage in args.stage:
        print("START", stage, utc(), flush=True)
        {
            "setup": setup,
            "functional": smoke,
            "idle": lambda: snapshot("idle"),
            "performance": lambda: batch(args.count, args.in_flight),
            "waiting": lambda: batch(args.waiting, args.in_flight, True),
            "resilience": resilience,
            "operations": operations,
        }[stage]()
        print("PASS", stage, utc(), flush=True)


def observe():
    from observability import observe as monitor

    monitor(
        SimpleNamespace(
            lab=SimpleNamespace(ns=NS, output=OUT),
            candidate=ROOT,
            driver=DRIVER,
            owner=LAB,
            labels={"test.iacstack.io/lab": LAB},
            apply=apply,
            namespace=lambda ns: apply(dict(apiVersion="v1", kind="Namespace", metadata=dict(name=ns))),
            k=lambda ns, *cmd, timeout=240: k("-n", ns, *cmd),
        )
    )


@contextmanager
def review_access():
    from observability import forward

    if DRIVER == "tekton":
        yield
        return
    reader = "artifact-reader"
    apply(obj("ServiceAccount", reader, EXEC, "v1"))
    grant(
        EXEC,
        reader,
        reader,
        [
            dict(apiGroups=["argoproj.io"], resources=["workflows"], verbs=["get"]),
            dict(apiGroups=[""], resources=["configmaps"], resourceNames=["bench-artifacts"], verbs=["get"]),
        ],
    )
    with forward(None, EXEC, "argo-workflows-server", 2746) as endpoint:
        token = k("-n", EXEC, "create", "token", reader, "--duration=10m").stdout.strip()
        with envpatch.dict(
            os.environ,
            IACSTACK_ARGO_URL=endpoint.replace("http:", "https:"),
            CURL_CA_BUNDLE=str(D / "ca.crt"),
            IACSTACK_ARGO_TOKEN=token,
        ):
            yield


def operations():
    with review_access():
        inspect_gate("compose-hold-x1")
    observe()


def inspect_gate(n, receipt="operations"):
    x = pending(n)
    for op in ("status", "steps"):
        text = cli(op, n)
        assert text.strip()
        (OUT / (op + ".txt")).write_text(text)
    assert "plan" in cli("steps", n)
    assert x["workflowUID"] in cli("status", n)
    logs = cli("logs", n, "--step", "plan")
    if DRIVER == "argo":
        assert logs.strip()
    plan = cli("plan", n)
    artifact = cli(
        "artifacts", n, "--step", "plan", "--artifact", "plan" if DRIVER == "tekton" else "plan-review-text"
    )
    assert plan == artifact and plan
    if DRIVER == "tekton":
        assert ["create"] in json.loads(plan)["actions"]
        lab.review(n, x)
    else:
        assert n in plan
    assert x["approval"]["preview"]["sha256"] == hashlib.sha256(plan.encode()).hexdigest()
    history = json.loads(command("helm", "history", "candidate", "-n", NS, "-o", "json").stdout)
    save(
        receipt,
        dict(
            phase=x["phase"],
            workflowUID=x["workflowUID"],
            reviewBytes=len(plan.encode()),
            currentHelmRevision=history[-1]["revision"],
            retainedNativeObjects=len(items(EXEC, native())),
            logBytes=len(logs.encode()),
        ),
    )


if __name__ == "__main__":
    main()

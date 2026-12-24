#!/usr/bin/env python3
"""Stress the real Kind/Argo/Terraform path without cloud credentials."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import time

from run import BASELINE, Lab, SOURCE, STACKS, TARGET, WORKFLOWS, cluster_prefix, configmap, require


def seconds(start, end):
    if not start or not end:
        return None
    def parse(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return round((parse(end) - parse(start)).total_seconds(), 3)


def percentiles(values):
    values = sorted(value for value in values if value is not None)
    return {"count": len(values), **{
        name: values[math.ceil(p * len(values)) - 1] if values else None
        for name, p in (("p50", .50), ("p95", .95), ("p99", .99), ("max", 1))
    }}


def controller_identity(lab):
    pods = lab.get(STACKS, "pods", selector="app=iacstack-controller")["items"]
    require(len(pods) == 1, f"Expected one controller pod; found {len(pods)}")
    return pods[0]["metadata"]["uid"], sum(
        c["restartCount"] for c in pods[0].get("status", {}).get("containerStatuses", [])
    )


def stack_resource(name):
    return {"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStack",
            "metadata": {"name": name, "namespace": STACKS,
                         "labels": {"test.iacstack.io/scenario": "kind-stress"}},
            "spec": {"sourceRef": {"repository": SOURCE, "path": "simulator"},
                     "workflowRef": {"name": "iacstack"}, "inputs": {"cidr": BASELINE}}}


def load(lab, args):
    label = f"level-{args.in_flight}" if args.ladder else "stress"
    start = time.monotonic()
    deadline = start + args.timeout
    baseline = controller_identity(lab)
    submitted, settled, workflows_seen = set(), {}, defaultdict(set)
    peak = {"in_flight": 0, "running_workflows": 0, "pending_workflows": 0,
            "pending_pods": 0, "running_pods": 0, "running_apply_nodes": 0}
    recorded = lab.diagnostics / f"{label}-samples.jsonl"
    samples = 0
    rows = []
    probe = f"{label}-probe"
    status = "failed"

    def submit(names):
        resources = [configmap(f"control-{name}", TARGET, {"mode": "run"}) for name in names]
        resources.extend(stack_resource(name) for name in names)
        lab.apply(*resources)
        submitted.update(names)
        peak["in_flight"] = max(peak["in_flight"], len(submitted) - len(settled))

    def inspect():
        nonlocal samples
        flows = {}
        running = pending = applies = 0
        for flow in lab.get(WORKFLOWS, "workflows")["items"]:
            name = flow["metadata"].get("labels", {}).get("iacstack.io/stack-name")
            if name not in submitted:
                continue
            flows[name] = flow
            workflows_seen[name].add(flow["metadata"]["uid"])
            require(len(workflows_seen[name]) == 1, f"Duplicate execution for {name}")
            phase = flow.get("status", {}).get("phase")
            running += phase == "Running"
            applies += sum(node.get("templateName") == "apply" and node.get("phase") == "Running"
                           for node in flow.get("status", {}).get("nodes", {}).values())
            pending += phase in (None, "", "Pending")
        for stack in lab.get(STACKS, "iacstacks", selector="test.iacstack.io/scenario=kind-stress")["items"]:
            name = stack["metadata"]["name"]
            run = stack.get("status", {}).get("execution", {})
            require(run.get("sequence", 0) <= 1, f"Unexpected second attempt for {name}")
            if name not in submitted or name in settled or not run.get("finishedAt"):
                continue
            flow = flows.get(name)
            if not flow or not flow.get("status", {}).get("finishedAt"):
                continue
            ws = flow["status"]
            settled[name] = (run.get("result"), ws.get("phase"))
            rows.append({"stack": name, "result": run.get("result"), "workflow_phase": ws.get("phase"),
                         "dispatch_s": seconds(stack["metadata"]["creationTimestamp"], flow["metadata"]["creationTimestamp"]),
                         "workflow_s": seconds(flow["metadata"]["creationTimestamp"], ws["finishedAt"]),
                         "publish_s": seconds(ws["finishedAt"], run["finishedAt"])})
        counts = {"running_workflows": running, "pending_workflows": pending,
                  "pending_pods": 0, "running_pods": 0, "running_apply_nodes": applies}
        relevant = {flow["metadata"]["name"] for flow in flows.values()}
        for pod in lab.get(WORKFLOWS, "pods")["items"]:
            meta = pod["metadata"]
            if meta.get("labels", {}).get("workflows.argoproj.io/workflow") not in relevant:
                continue
            phase = pod.get("status", {}).get("phase")
            counts["pending_pods"] += phase == "Pending"
            counts["running_pods"] += phase == "Running"
        for key, count in counts.items():
            peak[key] = max(peak[key], count)
        with recorded.open("a") as out:
            print(json.dumps({"elapsed_s": round(time.monotonic() - start, 2),
                              "submitted": len(submitted), "settled": len(settled), **counts}), file=out)
        if samples % 10 == 0:
            print(f"submitted={len(submitted)} settled={len(settled)} {counts}", flush=True)
        samples += 1

    def wait_until(done):
        while True:
            require(time.monotonic() < deadline, f"Timeout: {len(settled)}/{len(submitted)} settled")
            inspect()
            if done():
                return
            time.sleep(args.poll)

    try:
        while len(settled) < args.total:
            slots = args.in_flight - (len(submitted) - len(settled))
            batch = min(slots, args.total - len(submitted))
            if batch:
                # The Kubernetes state backend reserves a terminal "-<number>" for state chunks.
                submit([f"{label}-{i:04d}-stack" for i in range(len(submitted), len(submitted) + batch)])
            old = len(settled)
            wait_until(lambda: len(settled) > old)
        duration = time.monotonic() - start
        submit([probe])
        wait_until(lambda: probe in settled)
        require(controller_identity(lab) == baseline, "Controller pod was replaced or restarted")
        failures = {name: result for name, result in settled.items() if result != ("Ready", "Succeeded")}
        require(not failures, f"Unsuccessful executions: {failures}")
        targets = {cm["metadata"]["name"] for cm in lab.get(TARGET, "cm")["items"]}
        require(submitted <= targets, f"Missing Terraform-managed resources: {sorted(submitted - targets)}")
        state_names = {item["metadata"]["name"] for item in lab.get("e2e-state", "secrets")["items"]}
        require(all({f"tfstate-default-{name}", f"tfstate-default-{name}-0"} & state_names
                    for name in submitted),
                "Missing per-stack Terraform states")
        status = "passed"
    finally:
        measured = [row for row in rows if row["stack"] != probe]
        report = {"status": status, "requested": args.total, "in_flight_limit": args.in_flight,
                  "burst_settled": len(settled) - int(probe in settled),
                  "probe": settled.get(probe), "elapsed_s": round(time.monotonic() - start, 2),
                  "burst_elapsed_s": round(duration, 2) if "duration" in locals() else None,
                  "peak_sampled": peak, "samples": samples, "poll_s": args.poll,
                  "latency_s": {key: percentiles(row[key] for row in measured)
                                for key in ("dispatch_s", "workflow_s", "publish_s")},
                  "stacks": rows}
        (lab.diagnostics / f"{label}-summary.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({k: v for k, v in report.items() if k != "stacks"}, indent=2), flush=True)


def collect_bounded(lab):
    if not lab.kubeconfig.exists():
        return
    commands = {
        "pods.txt": ("-n", WORKFLOWS, "get", "pods", "-o", "wide"),
        "nodes.txt": ("describe", "nodes"),
        "events.txt": ("get", "events", "-A", "--sort-by=.lastTimestamp"),
        "controller.log": ("-n", STACKS, "logs", "deployment/iacstack-controller", "--tail=1000"),
        "controller-previous.log": ("-n", STACKS, "logs", "deployment/iacstack-controller", "--previous", "--tail=1000"),
        "argo.log": ("-n", WORKFLOWS, "logs", "deployment/argo-workflows-workflow-controller", "--tail=1000"),
    }
    for filename, command in commands.items():
        try:
            result = lab.kubectl("--request-timeout=15s", *command, check=False)
            (lab.diagnostics / filename).write_text(result.stdout + result.stderr)
        except (OSError, RuntimeError) as error:
            print(f"Diagnostic {filename}: {error}", flush=True)

    try:
        failed = lab.kubectl("--request-timeout=15s", "-n", WORKFLOWS, "get", "pods",
                            "--field-selector=status.phase=Failed", "-o", "name", check=False)
        for target in failed.stdout.splitlines()[:8]:
            log = lab.kubectl("--request-timeout=15s", "-n", WORKFLOWS, "logs",
                              target, "-c", "main", "--tail=80", check=False)
            (lab.diagnostics / f"{target.split('/')[-1]}.log").write_text(log.stdout + log.stderr)
    except (OSError, RuntimeError) as error:
        print(f"Failed pod diagnostics: {error}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster-prefix", default="iacstack-e2e", type=cluster_prefix)
    parser.add_argument("--ladder", action="store_true", help="Run 5/10/20/40; stop on first failed level.")
    parser.add_argument("--total", type=int, default=300)
    parser.add_argument("--in-flight", type=int, default=100)
    parser.add_argument("--timeout", type=int, default=2400)
    parser.add_argument("--poll", type=float, default=2)
    parser.add_argument("--diagnostics", required=True, type=Path)
    args = parser.parse_args()
    if not 1 <= args.in_flight <= args.total <= 300 or args.in_flight > 100 or args.poll < 1 or args.timeout < 1:
        parser.error("Use 1 <= in-flight <= total <= 300, in-flight <= 100 and poll >= 1")
    args.engine, args.scenario, args.keep_cluster = "terraform", ["stress"], False
    lab = Lab(args)
    try:
        lab.setup()
        if args.ladder:
            for size in (5, 10, 20, 40):
                print(f"\n=== Kind load level {size} ===", flush=True)
                args.total = args.in_flight = size
                load(lab, args)
        else:
            load(lab, args)
    finally:
        try:
            if lab.created:
                collect_bounded(lab)
        finally:
            if lab.created or lab.images_built:
                lab.close()


if __name__ == "__main__":
    main()

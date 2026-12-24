"""Summarize recorded Kubernetes observations. Does not access a cluster."""

from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from stress import percentiles, seconds


def read(root, name):
    return json.loads((root / (name + ".json")).read_text())


def utilization(samples):
    result = {}
    for stage in ("idle", "performance", "holding", "wait", "before-rejection", "after-rejection"):
        series = [r for r in samples if r["stage"] == stage]
        if not series:
            continue
        groups = {}
        for key in ("controller", "engine", "store", "runner", "assistant", "node"):
            selected = [s[key] for s in series if key in s]
            if selected:
                groups[key] = {
                    metric: percentiles([s[metric] for s in selected])
                    for metric in ("count", "cpu_m", "working_set_mib")
                }
                if key == "runner" and not any(s["working_set_mib"] for s in selected):
                    groups[key] = {
                        "count": groups[key]["count"],
                        "unavailable": "no positive working-set reading; see optional cgroup sample",
                    }
        result[stage] = dict(
            start=series[0]["at"],
            end=series[-1]["at"],
            samples=len(series),
            elapsed_s=seconds(series[0]["at"], series[-1]["at"]),
            groups=groups,
        )
    return result


def validate(root):
    report = {
        key: read(root, key)
        for key in (
            "profile",
            "performance",
            "holding",
            "idle-objects",
            "wait-objects",
            "after-restart",
            "after-termination",
            "after-failure",
            "provider-interruption",
            "operations",
            "observability",
        )
    }
    samples = [json.loads(line) for line in (root / "samples.jsonl").read_text().splitlines()]
    report["utilization"] = utilization(samples)
    for stage in ("idle", "wait"):
        window = report["utilization"][stage]
        assert window["samples"] >= 7 and window["elapsed_s"] >= 30
        assert all(
            window["groups"][component]["cpu_m"]["count"] > 0 for component in ("engine", "controller")
        )
    performance = report["performance"]
    rows = read(root, "performance-rows")
    states = read(root, "verified-states")
    receipts = read(root, "claims")
    assert len(receipts) == len(rows) == len({q["uid"] for q in receipts})
    assert {q["workflowUID"] for q in receipts} == {r["uid"] for r in rows}
    count = performance["count"]
    assert len(rows) == len({row["uid"] for row in rows}) == len(states) == count
    assert {r["name"] for r in rows} == set(states)
    assert (
        len({v["lineage"] for v in states.values()}) == len({v["target"] for v in states.values()}) == count
    )
    assert all(
        r["result"] == "Ready"
        and r["uid"] == r["claim"]
        and r["apply_nodes"] == 1
        and len(r["applyPods"]) == 1
        and r["sequence"] == 1
        and r["attempt"] == 0
        for r in rows
    )
    assert performance["workflows"]["peak"] <= performance["inflight"]
    for binary in ("terraform", "tofu"):
        subset = [r for r in rows if r["engine"] == binary]
        assert len(subset) == count // 2
        report[binary] = {
            k: percentiles([x[k] for x in subset]) for k in ("queue_s", "ready_s", "execution_s")
        }
    report["verified"] = dict(
        independentStates=count,
        uniqueWorkflows=count,
        claims=count,
        uniqueApplyPods=len({r["applyPods"][0] for r in rows}),
        serials=Counter(v["serial"] for v in states.values()),
    )
    assert report["verified"]["uniqueApplyPods"] == count
    held = read(root, "holding-rows")
    assert len(held) == report["holding"]["count"]
    assert all(not r["finished"] and not r["claim"] and not r["apply_nodes"] for r in held)
    checks = read(root, "wait-edges")
    assert len(checks) == 2 and all(c["pending"] == len(held) and c["activeRunnerPods"] == 0 for c in checks)
    if report["profile"]["engine"] == "tekton":
        expected = {r["uid"] for r in held}
        assert len(expected) == len(held)
        for check in checks:
            assert set(check["customRuns"]) == expected and len(set(check["customRuns"].values())) == len(
                held
            )
        assert checks[0]["customRuns"] == checks[1]["customRuns"]
        if (root / "after-rejection-counters.json").exists():
            receipt = read(root, "native-rejections")
            approved = next(r["uid"] for r in held if r["name"] == "compose-hold-x0")
            assert receipt == {uid: gate for uid, gate in checks[0]["customRuns"].items() if uid != approved}
    report["waitEvidence"] = checks
    if (root / "runner-cgroups.json").exists():
        intervals = read(root, "runner-cgroups")
        report["runnerSample"] = dict(
            start_epoch=min(r["ts"] - r["dt"] for r in intervals),
            end_epoch=max(r["ts"] for r in intervals),
            intervals=len(intervals),
        )
        for role in ("plan", "apply"):
            subset = [r for r in intervals if "-" + role + "-" in r["pod"]]
            report["runnerSample"][role] = dict(
                pods=len(set(r["pod"] for r in subset)),
                cpu_m=percentiles([r["cpu_m"] for r in subset]),
                current_mib=percentiles([r["current_mib"] for r in subset]),
            )
    if (root / "after-rejection-counters.json").exists():
        for stage in ("before-rejection", "after-rejection"):
            start, end = read(root, stage + "-counters")
            assert start["values"].keys() == end["values"].keys()
            elapsed = seconds(start["at"], end["at"])
            assert elapsed > 0
            totals = Counter()
            for uid, metrics in end["values"].items():
                for k, v in metrics.items():
                    if k in start["values"][uid]:
                        delta = v - start["values"][uid][k]
                        assert delta >= 0
                        totals[k] += delta
            cpu = totals.pop("cpu")
            periods = {k: totals.pop(k) for k in list(totals) if k.startswith("cfs.")}
            requests = {k: totals.pop(k) for k in list(totals) if k.startswith("api.")}
            report[stage] = dict(
                controller_process_m=round(1000 * cpu / elapsed, 2),
                elapsed_s=elapsed,
                reconciliation_per_s=round(sum(totals.values()) / elapsed, 2),
                results=totals,
                apiRequests=requests or None,
                cfsPeriods=periods or None,
                objects=read(root, stage + "-objects"),
            )
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    root = Path(sys.argv[1])
    summary = validate(root)
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("PASS verified benchmark summary", summary["verified"])

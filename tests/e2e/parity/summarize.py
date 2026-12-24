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
    for stage in ("idle", "performance", "holding", "wait"):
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
    report["waitEvidence"] = checks
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    root = Path(sys.argv[1])
    summary = validate(root)
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("PASS verified benchmark summary", summary["verified"])

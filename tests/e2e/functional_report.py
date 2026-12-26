"""Offline functional observations. No suite imports, verdicts or raw logs."""

import json
from pathlib import Path
import re
import runpy
import sys
from datetime import datetime


EXPECT = {
    "deletion": "Verified destruction and observable Destroyed state",
    "suspended-deletion": "Target preserved while waiting, then verifiable deletion outcome",
    "exclusive": "Individual request reaches an observable outcome with base inputs preserved",
}
UTC = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?Z"
MARKER = re.compile(
    rf"({UTC}) "
    r"(START|FAIL|PASS) case=(deletion|suspended-deletion|exclusive) "
    r"engine=(tekton|argo) binary=(terraform|tofu) child=(none|Workflow|PipelineRun) "
    r"check=(scenario|line_[1-9][0-9]{0,5}|completed|verified)"
)
FIELDS = {
    "first_divergence": {"preparation", "observation", "cli", "wait", "completion"},
    "timeout": {"suspected", "confirmed", "not_observed"},
    "last_observed": {"preparation", "scheduled", "waiting", "running", "pending", "waiting_pending"},
    "terminal": {"Destroyed", "Verified", "NoChanges", "Blocked", "Cancelled", "Failed"},
    "target": {"preserved", "removed"},
}


def require(condition):
    if not condition:
        raise ValueError("Invalid observation")


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(UTC, value))
    return datetime.fromisoformat(value[:-1] + "+00:00")


def seconds(start, end):
    elapsed = (timestamp(end) - timestamp(start)).total_seconds()
    require(elapsed >= 0)
    return round(elapsed, 3)


def marker(value):
    require(isinstance(value, str))
    match = MARKER.fullmatch(value)
    require(match is not None)
    timestamp(match[1])
    return match.groups()


def observation(item):
    require(isinstance(item, dict))
    source = item.get("source")
    row = dict(source=source, duration_seconds=None, checkpoint_gap_seconds=None,
               location=None, timeout_limit_seconds=None)
    if source == "ci":
        allowed = {"source", "run", "job", "start", "end", "checkpoint_at", "number", "attempt"}
        for key in ("run", "job"):
            require(type(item.get(key)) is int and 0 < item[key] < 10**15)
            row[key] = item[key]
        for key in ("number", "attempt"):
            if key in item:
                require(type(item[key]) is int and 0 < item[key] < 10**9)
                row[key] = item[key]
        if "end" not in item:
            start, event, case, engine, binary, child, check = marker(item.get("start"))
            require(event == "START" and check == "scenario" and "checkpoint_at" not in item)
            row.update(result="incomplete", started_at=start)
        else:
            end, result, case, engine, binary, child, check = marker(item["end"])
            require(result in ("FAIL", "PASS"))
            row.update(result=result, finished_at=end, check=check)
            if "start" in item:
                start, event, *context = marker(item["start"])
                require(event == "START" and context == [case, engine, binary, child, "scenario"])
                row.update(started_at=start, duration_seconds=seconds(start, end))
            if "checkpoint_at" in item:
                row.update(checkpoint_at=item["checkpoint_at"],
                           checkpoint_gap_seconds=seconds(item["checkpoint_at"], end))
            if result == "FAIL" and check.startswith("line_"):
                row["location"] = check
    elif source == "local_kind":
        allowed = {"source", "case", "engine", "binary", "result", "line",
                   "started_at", "finished_at"}
        case, engine, binary = (item.get(k) for k in ("case", "engine", "binary"))
        require(item.get("result") in ("PASS", "FAIL", "incomplete"))
        row["result"] = item["result"]
        if "line" in item:
            require(type(item["line"]) is int and 0 < item["line"] <= 999999)
            row["location"] = f"line_{item['line']}"
        if "started_at" in item or "finished_at" in item:
            start, end = item.get("started_at"), item.get("finished_at")
            require(start is not None and end is not None)
            row.update(started_at=start, finished_at=end, duration_seconds=seconds(start, end))
    else:
        # An in-memory scheduling observation has no engine run or workflow result.
        require(item == {"source": "fixture", "case": "exclusive",
                         "observation": "scheduled_inputs_preserved"})
        return dict(row, case="exclusive", engine=None, binary=None, result="partial",
                    expected="Scheduling and input preservation only",
                    observed="scheduled_inputs_preserved", last_observed="scheduled",
                    first_divergence=None, timeout=None, terminal=None, target=None)

    require(case in EXPECT and engine in ("argo", "tekton") and binary in ("terraform", "tofu"))
    require(item.keys() <= allowed | FIELDS.keys() | {"timeout_limit_seconds"})
    row.update(case=case, engine=engine, binary=binary, expected=EXPECT[case])
    for key, options in FIELDS.items():
        value = item.get(key)
        require(value is None or value in options)
        row[key] = value
    if "timeout_limit_seconds" in item:
        limit = item["timeout_limit_seconds"]
        require(type(limit) is int and limit > 0)
        row["timeout_limit_seconds"] = limit
    if row["result"] == "PASS":
        require(row["first_divergence"] is None and row["timeout"] not in ("confirmed", "suspected"))
    return row


def present(data):
    require(isinstance(data, dict) and set(data) == {"version", "revision", "observations"})
    require(re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", data["version"]))
    require(re.fullmatch(r"[0-9a-f]{40}", data["revision"]))
    items = data["observations"]
    require(isinstance(items, list) and items)
    return dict(schema="functional-diagnostic/v1", change_scope="report_only",
                version=data["version"], revision=data["revision"],
                observations=[observation(item) for item in items])


def render_markers(lines):
    """Only format rows produced by the adjacent bounded collector."""
    collector = runpy.run_path(str(Path(__file__).with_name("functional_capture.py")))
    data = collector["capture"](lines)
    columns = ("case", "engine", "binary", "expected", "observed", "duration_seconds",
               "terminal", "timeout", "first_divergence", "location")
    metadata = ("change_scope", "origin", "source", "version")
    print(" ".join(f"{key}={data[key]}" for key in metadata))
    print(*columns, sep="\t")
    for row in data["observations"]:
        print(*(row[key] if row[key] is not None else "-" for key in columns), sep="\t")


def main():
    try:
        if sys.argv[1:] == ["--markers"]:
            render_markers(sys.stdin)
            return 0
        print(json.dumps(present(json.load(sys.stdin)), indent=2))
    except (TypeError, ValueError):
        print("Expected structured functional observations", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

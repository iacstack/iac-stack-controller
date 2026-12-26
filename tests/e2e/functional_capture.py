"""Pair bounded test markers from one attempt. No runner, log or cluster access."""

import json
import re
import sys
from datetime import datetime


MARKER = re.compile(
    r"(?:(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?Z) )?"
    r"(START|ASSERT|PASS|FAIL|BLOCKED|SKIP|TIMEOUT) case=([a-z0-9-]{1,64}) "
    r"engine=(argo|tekton|mixed|none) binary=(terraform|tofu|both|none) "
    r"child=(?:none|CustomRun|TaskRun|Workflow|PipelineRun) check=([a-z0-9_-]{1,64})"
    r"(?: divergence=(preparation|observation|cli|wait|completion))?"
    r"(?: terminal=(Completed|Verified|NoChanges|Failed|Blocked|Cancelled|Destroyed))?"
    r"(?: timeout=(confirmed|suspected|not_observed))?"
)


def require(valid):
    if not valid:
        raise ValueError("Invalid evidence stream")


def capture(lines):
    """One JSON header followed by markers. Only explicitly listed case names leave here."""
    lines = iter(lines)
    header = json.loads(next(lines, ""))
    require(isinstance(header, dict) and set(header) == {"version", "source", "origin", "expected"})
    require(re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", header["version"]))
    require(header["source"] in ("fixture", "execution"))
    require(header["origin"] in ("synthetic", "recorded"))
    expected = header.pop("expected")
    require(isinstance(expected, dict) and expected)
    for name, result in expected.items():
        require(re.fullmatch(r"[a-z0-9-]{1,64}", name))
        require(result in ("PASS", "FAIL", "BLOCKED", "SKIP", "TIMEOUT"))

    active = {}
    rows = []
    for line in lines:
        if not line.strip():
            continue
        match = MARKER.fullmatch(line.rstrip("\r\n"))
        require(match)
        at, event, case, engine, binary, check, step, terminal, timeout = match.groups()
        require(case in expected)
        when = datetime.fromisoformat(at[:-1] + "+00:00") if at else None
        key = case, engine, binary
        if event in ("START", "ASSERT"):
            require(step is None and terminal is None and timeout is None)
            if event == "START":
                require(key not in active)
                active[key] = when
            continue
        require(step is None or event in ("FAIL", "BLOCKED", "TIMEOUT"))
        require(event != "TIMEOUT" or timeout in (None, "confirmed"))
        require(event != "PASS" or timeout in (None, "not_observed"))
        started = active.pop(key, None)
        elapsed = None
        if started is not None and when is not None:
            require(when >= started)
            elapsed = round((when - started).total_seconds(), 3)
        # A failure marker locates an observation, not necessarily its first cause.
        location = check if re.fullmatch(r"line_[1-9][0-9]{0,5}", check) else None
        rows.append(dict(case=case, engine=engine, binary=binary, expected=expected[case],
                         observed=event, duration_seconds=elapsed, terminal=terminal,
                         first_divergence=step, timeout="confirmed" if event == "TIMEOUT" else timeout,
                         location=location if event in ("FAIL", "BLOCKED", "TIMEOUT") else None))

    for case, engine, binary in active:
        rows.append(dict(case=case, engine=engine, binary=binary, expected=expected[case],
                         observed="incomplete", duration_seconds=None, terminal=None,
                         first_divergence=None, timeout=None, location=None))
    require(rows)
    return dict(schema="functional-capture/v1", change_scope="report_only",
                **header, observations=rows)


def main():
    try:
        print(json.dumps(capture(sys.stdin), indent=2))
    except (ValueError, TypeError):
        print("Invalid evidence stream", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Bounded Tekton regression evidence. Never derive fields from a live object or log."""

import os
import re


def report(result, case, binary, check, child="none"):
    if (
        result not in {"START", "ASSERT", "PASS", "FAIL"}
        or binary not in {"terraform", "tofu"}
        or child not in {"none", "PipelineRun", "CustomRun", "TaskRun"}
        or not re.fullmatch(r"[a-z0-9-]{1,64}", case)
        or not re.fullmatch(r"[a-z0-9_]{1,64}", check)
    ):
        raise ValueError("invalid parity evidence")
    line = f"{result} case={case} engine=tekton binary={binary} child={child} check={check}"
    if channel := os.getenv("PARITY_REPORT_FD"):
        os.write(int(channel), (line + "\n").encode("ascii"))
    else:
        print(line, flush=True)
    return line

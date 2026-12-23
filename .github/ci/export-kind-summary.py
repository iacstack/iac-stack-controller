#!/usr/bin/env python3
"""Export bounded Kind CI metadata; never inspect or copy diagnostics."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SELECTIONS = {
    "v0.4.0-operational-contract": "reconciliation-triggers managed-approval multinamespace",
    "smoke": "quickstart",
    "governance": "governed approvals ondemand-governance",
    "independent": "independent concurrency quickstart",
    "lifecycle": "dependencies deletion suspended-deletion reconciliation-triggers multinamespace",
    "recovery": "retries disappearance",
    "active-execution": "approved-stale restart-active changed-target",
    "adoption": "partial-apply brownfield",
}


def real_directory(value):
    path = Path(os.path.abspath(value))
    if path != path.resolve(strict=True) or not path.is_dir():
        raise ValueError("directory")
    return path


def source_identity(value):
    source = real_directory(value)
    def git(ref):
        return subprocess.check_output(
            ["git", "-C", str(source), "rev-parse", ref],
            stderr=subprocess.DEVNULL, text=True).strip()
    if Path(git("--show-toplevel")) != source:
        raise ValueError("worktree root")
    sha, tree = git("HEAD"), git("HEAD^{tree}")
    if not all(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", v) for v in (sha, tree)):
        raise ValueError("source identity")
    return source, {"sha": sha, "tree": tree}


def execution(outcome, code, started, finished):
    outcome = outcome or "unknown"
    if outcome not in ("success", "failure", "cancelled", "skipped", "unknown"):
        raise ValueError("outcome")
    if code and (not re.fullmatch(r"0|[1-9][0-9]{0,2}", code) or int(code) > 255):
        raise ValueError("exit code")
    exit_code = int(code) if code else None
    result = "incomplete"
    if outcome == "success" and exit_code == 0:
        result = "passed"
    elif outcome == "cancelled":
        result = "cancelled"
    elif outcome == "failure" or (outcome == "success" and exit_code not in (None, 0)):
        result = "failed"
    elif outcome == "skipped" and exit_code is None:
        result = "not_run"
    item = {"step_outcome": outcome, "exit_code": exit_code, "result": result}
    if started and finished:
        if not all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", v)
                   for v in (started, finished)):
            raise ValueError("timing")
        a, b = (dt.datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ") for v in (started, finished))
        seconds = int((b - a).total_seconds())
        if not 0 <= seconds <= 86400:
            raise ValueError("duration")
        item.update(started_at=started, finished_at=finished, duration_seconds=seconds)
    return item


def export(args):
    source, identity = source_identity(args.source)
    if args.engine not in ("terraform", "tofu") or args.group not in SELECTIONS:
        raise ValueError("selection")
    scenarios = args.scenarios.split()
    if scenarios != SELECTIONS[args.group].split():
        raise ValueError("scenarios")
    run = execution(args.outcome, args.exit_code, args.started_at, args.finished_at)
    summary = {"schema": "iacstack.kind-ci/v1", "source": identity,
               "selection": {"engine": args.engine, "group": args.group, "scenarios": scenarios},
               "execution": run}
    output = Path(os.path.abspath(args.output))
    parent = real_directory(output.parent)
    if output == source or source in output.parents or output in source.parents:
        raise ValueError("export outside source")
    # A fresh directory and exclusive file prevent uploading pre-existing payloads.
    parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.mkdir(output.name, mode=0o700, dir_fd=parent_fd)
        folder_fd = os.open(output.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            fd = os.open("summary.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=folder_fd)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(summary, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            os.close(folder_fd)
    finally:
        os.close(parent_fd)
    # Upload is conditional on this marker, including safely exported failure summaries.
    if os.environ.get("GITHUB_OUTPUT"):
        fd = os.open(os.environ["GITHUB_OUTPUT"], os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("ready=true\n")
    print("Kind summary result: " + run["result"])
    return 0 if run["result"] == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "output", "engine", "group", "scenarios"):
        parser.add_argument("--" + key, required=True)
    for key in ("outcome", "exit-code", "started-at", "finished-at"):
        parser.add_argument("--" + key, default="")
    args = parser.parse_args()
    try:
        return export(args)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Kind summary export refused invalid metadata or paths", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

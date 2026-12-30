# SPDX-License-Identifier: Apache-2.0
"""Source receipts for one isolated Kind matrix. Never release evidence."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.error

import cycle as c
import origin


def admission():
    env = os.environ
    c.need(env["GITHUB_REPOSITORY"] == origin.REPO, "Wrong repository")
    if env["GITHUB_EVENT_NAME"] == "pull_request":
        return "pr-diagnostic-only"
    c.need(env["GITHUB_EVENT_NAME"] == "push" and env["GITHUB_REF"] == origin.REF
           and env["GITHUB_REF_PROTECTED"] == "true"
           and env["GITHUB_WORKFLOW_REF"] == origin.REPO + "/" + origin.PATH + "@" + origin.REF
           and env["GITHUB_WORKFLOW_SHA"] == env["GITHUB_SHA"], "Wrong source workflow")
    source = c.gate["source_id"](c.ROOT)
    c.need(source["candidateSHA"] == env["GITHUB_SHA"], "Wrong checkout")
    origin.current(source["candidateSHA"], source["candidateTree"], origin.api)
    return "protected-source-only"



def key(group):
    return group.replace("/", "_").replace("-", "_")


def scope():
    source = c.gate["source_id"](c.ROOT)
    c.need(source["candidateSHA"] == os.environ["PRODUCT_SHA"], "Checkout mismatch")
    c.need(not subprocess.check_output(["git", "status", "--porcelain"]), "Dirty checkout")
    return dict(source, event=os.environ["GITHUB_EVENT_NAME"], ref=os.environ["GITHUB_REF"], run=os.environ["GITHUB_RUN_ID"], attempt=os.environ["GITHUB_RUN_ATTEMPT"],
                workflow=os.environ["GITHUB_WORKFLOW_SHA"], repository=os.environ["GITHUB_REPOSITORY"],
                catalog=c.digest(c.encode(c.catalog())), platform="ubuntu-24.04/X64", kind="v0.30.0")


def diagnostic(group, cases, log, code, clean, source):
    case, reason = c.profiles.failure_detail(log, cases)
    trace = c.profiles.safe_trace(log)
    if not group.startswith("argo/"):
        with log.open(errors="replace") as stream:
            for line in stream:
                match = re.fullmatch(r"SOURCE ((?:(?:lab|run|suite|roles|ondemand_governance)_[0-9]{1,4}|unknown)-(?:helm-upgrade|helm-install|docker-build|kubectl|timeout|assertion|not-found|failure|unknown))", line.strip())
                if not match:
                    match = re.fullmatch(r"SOURCE (" + c.profiles.DETAIL + ")", line.strip())
                if match:
                    trace = match[1]
                    break
    row = dict(group=group, case=case, reason=reason, trace=trace, exit=code,
               cleanup=clean, sha=source["candidateSHA"], tree=source["candidateTree"])
    message = "Kind first failure " + json.dumps(row, sort_keys=True)
    print(message, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print(message, file=summary)


def run(group):
    before = scope()
    c.need(__debug__ and not os.getenv("PYTHONOPTIMIZE") and os.environ["RUNNER_ARCH"] == "X64"
           and os.environ["GITHUB_EVENT_NAME"] in ("push", "pull_request") and c.empty()
           and not any(k.startswith(("AWS_", "GH_TOKEN", "GITHUB_TOKEN")) for k in os.environ),
           "Expected empty credential-free Kind worker")
    cases = c.catalog()[group]
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        folder = Path(tmp)
        os.environ["KUBECONFIG"] = str(folder / "config")
        log, code, clean = c.run_group(group, cases, folder)
        state = c.status(group, cases, log, code, clean)
        c.need(scope() == before, "Source changed")
        record = dict(scope=before, group=group, cases=cases, state=state, clean=clean,
                      code=code, logSHA256=c.sha(log))
        print(c.encode(record).decode(), flush=True)
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(key(group) + "=" + c.encode(record).decode())
        if state != "PASS":
            diagnostic(group, cases, log, code, clean, before)
        c.need(state == "PASS", "Group failed or cleanup incomplete")


def aggregate(expected, matrix, outputs):
    groups = c.catalog()
    states = {}
    invalid = set(outputs) - {key(g) for g in groups}
    for group, cases in groups.items():
        try:
            row = json.loads(outputs[key(group)])
            if (row["scope"] == expected and row["group"] == group and row["cases"] == cases
                    and row["state"] == "PASS" and row["clean"] is True
                    and type(row["code"]) is int and row["code"] == 0
                    and re.fullmatch("[0-9a-f]{64}", row["logSHA256"])):
                states.update(dict.fromkeys(c.ids({group: cases}), "PASS"))
        except (KeyError, TypeError, ValueError):
            continue
    result = c.result(states, {"eksRequested": False})
    if invalid or matrix != "success":
        result.update(kind="FAIL", verdict="FAIL")
    return dict(result, evidence="pr-diagnostic-only", scope=expected, matrix=matrix)


def coverage():
    # Keep group credits separate from admission. Only the final verdict gates CI.
    phase = "checkout"
    expected = {}
    matrix = os.environ.get("MATRIX_RESULT", "invalid")
    report = None
    try:
        expected = scope()
        phase = "receipts"
        outputs = json.loads(os.environ["RECEIPTS"])
        c.need(isinstance(outputs, dict), "Invalid receipt map")
        report = aggregate(expected, matrix, outputs)
        phase = "dependencies"
        report["archives"] = os.environ["ARCHIVES_RESULT"]
        report["preflight"] = os.environ["PREFLIGHT_RESULT"]
        if report["archives"] != "success" or report["preflight"] != "success":
            report["verdict"] = "FAIL"
        phase = "admission"
        report["evidence"] = admission()
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        if report is None:
            report = aggregate(expected, matrix, {})
        # No exception text, URL, raw input, headers or child-process output.
        reason = "invalid-input"
        if isinstance(error, urllib.error.HTTPError):
            reason = "github-http-" + str(error.code)
        elif isinstance(error, OSError):
            reason = "io-error"
        elif isinstance(error, subprocess.CalledProcessError):
            reason = "command-failed"
        report.update(verdict="FAIL", evidence="unverified", failurePhase=phase, reason=reason)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run", "aggregate", "preflight"])
    parser.add_argument("--group", choices=c.catalog())
    args = parser.parse_args()
    os.chdir(c.ROOT)
    if args.action == "preflight":
        print(admission())
        return
    if args.action == "run":
        return run(args.group)
    c.emit(coverage())


if __name__ == "__main__":
    main()

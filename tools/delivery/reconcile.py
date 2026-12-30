# SPDX-License-Identifier: Apache-2.0
"""Narrow, read-only appeal of the 0.8.7 aggregation failure. Never writes checks."""
import json
import re
import sys

import hosted
import origin

c = hosted.c
g = c.gate
need = c.need
SHA = "8a94e457b5138021ca729b38e9a6d31aac17c39f"
TREE = "b6a97fc0c3afbd51fa4b9794db5e1b0617907534"
WORKFLOW = "8dc58112272632a8b2870057e7276e1fe3babc8a2ea11230d341b03d082966ba"
RECEIPTS = "1611536314ba5d7371101e976343e12d3bb0321983b84a0ef1e289bca292d6ad"
RUN = 52619877286
COVERAGE = 162888797652


def receipt_log(job, raw):
    # Do not emit the log, authenticated redirects, exception values or headers.
    lines = raw.decode("utf-8").splitlines()
    if job != COVERAGE:
        row, = [line[line.index("{"):] for line in lines if re.search(r'Z \{"cases":\[', line)]
        return row
    for key in ("PREFLIGHT_RESULT", "MATRIX_RESULT", "ARCHIVES_RESULT"):
        need(sum(line.endswith(" " + key + ": success") for line in lines) == 1, "Missing dependency")
    report, = [json.loads(line[line.index("{"):]) for line in lines if 'Z {"eks":' in line]
    need(report == hosted.aggregate({}, "invalid", {}), "Different failure signature")
    rows = {}
    for line in lines:
        if "logSHA256" in line:
            key, value = next(iter(json.loads("{" + line.strip().rstrip(",") + "}").items()))
            need(key not in rows, "Duplicate receipt")
            rows[key] = value
    need(c.digest(c.encode(rows)) == RECEIPTS, "Original receipt digest mismatch")
    return rows


def verify(get=g["gh"], fetch=g["github_read"]):
    origin.current(SHA, TREE, get)
    need(g["sha"](c.ROOT / origin.PATH) == WORKFLOW, "Workflow changed")
    url = f"actions/runs/{RUN}"
    run = get(url)
    need(run["id"] == RUN and run["run_attempt"] == 1 and run["event"] == "push"
         and run["head_branch"] == c.BRANCH and run["head_sha"] == SHA and run["path"] == origin.PATH
         and run["repository"]["full_name"] == run["head_repository"]["full_name"] == origin.REPO
         and run["status"] == "completed" and run["conclusion"] == "failure", "Wrong original run")
    groups = c.catalog()
    expected = {"preview", "archives", "coverage"} | {"integration (" + name + ")" for name in groups}
    data = get(url + "/attempts/1/jobs?per_page=100")
    jobs = {}
    for job in data["jobs"]:
        name = job["name"]
        need(job["head_sha"] == SHA and job["run_id"] == RUN and job["run_attempt"] == 1
             and job["status"] == "completed" and "ubuntu-24.04" in job["labels"]
             and job["conclusion"] == ("failure" if name == "coverage" else "success"),
             "Unexpected job identity or conclusion")
        jobs[name] = job["id"]
        if name == "coverage":
            failed = [s["name"] for s in job["steps"] if s["conclusion"] == "failure"]
            need(failed == ["Require complete Kind group evidence and archive checks"], "Different failure")
    need(set(jobs) == expected and len(set(jobs.values())) == data["total_count"] == len(data["jobs"]) ==
         len(expected) and jobs["coverage"] == COVERAGE, "Unexpected jobs")

    def read(job):
        return receipt_log(job, fetch("actions/jobs/" + g["run_id"](job) + "/logs"))

    rows = read(COVERAGE)
    for name in groups:
        need(read(jobs["integration (" + name + ")"]) == rows[hosted.key(name)], "Producer mismatch")
    scope = dict(candidateSHA=SHA, candidateTree=TREE, event="push", ref=origin.REF, run=str(RUN),
                 attempt="1", workflow=SHA, repository=origin.REPO, catalog=c.digest(c.encode(groups)),
                 platform="ubuntu-24.04/X64", kind="v0.30.0")
    result = hosted.aggregate(scope, "success", rows)
    need(result["verdict"] == "PASS" and result["required"] == result["passed"] == 146,
         "Incomplete group or cleanup")
    return dict(scope=scope, jobs=jobs, originalConclusion="failure", originalCoverage="failure",
                sourceDecision="complete-receipts", passed=result["passed"], cleanGroups=len(groups),
                receiptsSHA256=RECEIPTS, workflowSHA256=WORKFLOW, publication="DISABLED")


if __name__ == "__main__":
    try:
        record = verify()
        print(c.encode(dict(record, decisionSHA256=c.digest(c.encode(record)))).decode())
    except Exception as error:
        print("BLOCKED: source reconciliation", type(error).__name__, file=sys.stderr)
        raise SystemExit(1)

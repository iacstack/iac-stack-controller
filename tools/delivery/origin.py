# SPDX-License-Identifier: Apache-2.0
"""Read-only verification of complete protected source runs, never a release grant."""
import argparse
import json
import re
import time
import urllib.error
import urllib.request

import cycle as c

REPO = "iacstack/iac-stack-controller"
PATH = ".github/workflows/delivery-preview.yml"
REF = "refs/heads/" + c.BRANCH


def api(path):
    # Retry only transient reads. Never retry a protection or identity mismatch.
    for attempt in range(3):
        try:
            with urllib.request.urlopen("https://api.github.com/repos/" + REPO + "/" + path, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if attempt == 2 or error.code not in {408, 429, 500, 502, 503, 504}:
                raise
            delay = int(error.headers.get("Retry-After", 2 ** attempt))
            if not 0 <= delay <= 30:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            delay = 2 ** attempt
        time.sleep(delay)


def current(sha, tree, get):
    branch = get("branches/test%2Frelease-homologation")
    c.need(branch["name"] == c.BRANCH and branch["protected"] is True
           and branch["commit"]["sha"] == sha, "Unprotected or superseded candidate")
    c.need(get("git/commits/" + sha)["tree"]["sha"] == tree, "Wrong remote tree")
    rules = get("rules/branches/test%2Frelease-homologation")
    types = {r["type"] for r in rules}
    c.need({"deletion", "non_fast_forward", "pull_request", "required_linear_history"} <= types,
           "Missing branch safeguards")
    checks = {item["context"] for r in rules if r["type"] == "required_status_checks"
              if r["parameters"].get("strict_required_status_checks_policy") is True
              for item in r["parameters"]["required_status_checks"] if item.get("integration_id") == 15368}
    c.need({"CI gate", "coverage"} <= checks, "Missing required status checks")


def verify(source, run_id, attempt, get=api):
    sha, tree = source["candidateSHA"], source["candidateTree"]
    c.need(all(re.fullmatch("[0-9a-f]{40}", s) for s in (sha, tree))
           and run_id > 0 and attempt > 0, "Invalid identity")
    url = "actions/runs/" + str(run_id)
    run = get(url)
    c.need(run["id"] == run_id and run["run_attempt"] == attempt and run["event"] == "push"
           and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO
           and run["path"] == PATH and run["head_branch"] == c.BRANCH and run["head_sha"] == sha
           and run["status"] == "completed" and run["conclusion"] == "success", "Wrong source run")
    jobs = get(url + "/attempts/" + str(attempt) + "/jobs?per_page=100")
    groups = c.catalog()
    expected = {"preview", "archives", "coverage"} | {"integration (" + g + ")" for g in groups}
    rows = jobs["jobs"]
    c.need(jobs["total_count"] == len(rows) == len(expected) == len({j["id"] for j in rows})
           and {j["name"] for j in rows} == expected, "Incomplete job set")
    for j in rows:
        c.need(j["head_sha"] == sha and j["run_id"] == run_id and j["run_attempt"] == attempt
               and j["status"] == "completed" and j["conclusion"] == "success"
               and "ubuntu-24.04" in j["labels"], "Stale or failed job")
    current(sha, tree, get)
    return dict(source, repository=REPO, workflow=PATH, run=run_id, attempt=attempt,
                jobs={j["name"]: j["id"] for j in rows}, cases=c.ids(groups),
                catalogSHA256=c.digest(c.encode(groups)), evidence="source-only",
                eks="NOT_RUN", publication="DISABLED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    args = parser.parse_args()
    c.need(not c.gate["git"](c.ROOT, "status", "--porcelain"), "Clean checkout required")
    record = verify(c.gate["source_id"](c.ROOT), args.run, args.attempt)
    print(c.encode(dict(record, receiptSHA256=c.digest(c.encode(record)))).decode())

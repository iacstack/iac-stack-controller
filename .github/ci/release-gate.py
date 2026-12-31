#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Version-independent release evidence gate. No registry writes."""
import argparse
from datetime import datetime, timezone
import platform
import zipfile
import base64
from functools import lru_cache
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import tarfile
import shutil
import time

REPO = "iacstack/iac-stack-controller"
SHA = re.compile(r"[a-f0-9]{40}")
HASH = re.compile(r"[a-f0-9]{64}")
VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(alpha|beta|rc)\.(0|[1-9][0-9]*))?")
ID = re.compile(r"[a-zA-Z0-9_.:-]{1,100}")
BRANCH = re.compile(r"[a-zA-Z0-9_./-]{1,160}")
TARGETS = {"controller", "runner-opentofu", "runner-terraform", "chart"}
is_native = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/release_profile.py"))["native"]
CPUS = ("amd64", "arm64")


def targets_for(version):
    return TARGETS | ({"runner-ansible"} if is_native(version) else set())


sys.dont_write_bytecode = True
CONTROL = Path(__file__).resolve().parents[2]
plugin = runpy.run_path(str(CONTROL / ".github/ci/release-cli.py"))
# Only these paths can differ when mapping functional test source to the
# packaged candidate. All unknown paths (including Dockerfile, chart, code,
# dependencies, runner assets and build scripts) require exact identity.
HARNESS = (".github/workflows/", "tests/")
ENVIRONMENTS = {"Kind", "EKS"}
ENGINES = {"argo", "tekton"}
TOOLS = {"terraform", "tofu"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    need(path.is_file() and not path.is_symlink(), "Missing or linked evidence")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16 * 1024**2,
         "Missing, linked or oversized JSON evidence")
    def pairs(items):
        data = {}
        for key, value in items:
            need(key not in data, "Duplicate JSON key: " + key)
            data[key] = value
        return data
    return json.loads(path.read_bytes(), object_pairs_hook=pairs)


def write(path, value):
    with path.open("xb") as stream:
        stream.write(encode(value))


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def github_read(endpoint):
    # gh protects terminals against control sequences. Only an exact job log
    # may contain ANSI output here. Capture it privately for eks_log_proof;
    # never stream any part of a log or a signed redirect to a terminal.
    command = ["gh", "api", "repos/" + REPO + "/" + endpoint]
    is_log = re.fullmatch(r"actions/jobs/[1-9][0-9]*/logs", endpoint)
    for attempt in range(3):
        try:
            return subprocess.check_output(command, stderr=subprocess.PIPE, timeout=90)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            if attempt == 2:
                raise ValueError("GitHub evidence read failed: " + endpoint) from None
            if (is_log and b"--allow-escape-sequences" in (exc.stderr or b"")
                    and "--allow-escape-sequences" not in command):
                command = command + ["--allow-escape-sequences"]
                continue
            time.sleep(2 ** attempt)


# Branch tips, protection, deployments, job states and release assets change
# while the coordinator is running. Cache only content pinned by commit.
def gh(endpoint):
    if re.fullmatch(r"contents/[^?]+[?]ref=[0-9a-f]{40}", endpoint):
        return pinned_content(endpoint)
    return json.loads(github_read(endpoint))


@lru_cache(maxsize=2048)
def pinned_content(endpoint):
    return json.loads(github_read(endpoint))


def trusted_main(path):
    main = gh("git/ref/heads/main")["object"]["sha"]
    need(SHA.fullmatch(main), "Unverified main identity")
    result = gh("contents/" + path + "?ref=" + main)
    need(result.get("type") == "file" and result.get("path") == path and result.get("encoding") == "base64",
         "Missing trusted main record")
    raw = base64.b64decode("".join(result["content"].split()), validate=True)
    need(len(raw) <= 16 * 1024**2, "Oversized main record")
    return json.loads(raw), main, digest(raw)


def private_dir(path):
    need(path.is_absolute() and path.is_dir() and not path.is_symlink(), "Explicit existing private directory required")
    need(path.resolve() == path and path.stat().st_uid == os.getuid()
         and not path.stat().st_mode & 0o077, "Private release directory must be owned and mode 0700")
    return path


def source_id(root):
    return dict(candidateSHA=git(root, "rev-parse", "HEAD"), candidateTree=git(root, "rev-parse", "HEAD^{tree}"))


I6 = "81e31b07149e99becf37a5012faa8b7c2860ff6c"
X03 = "daac6eaa20115fe54473a1568b71a393254d72d9"


def check_delivery_delta(root, scope, folder):
    """Retain original evidence only alongside a separately reviewed, exact delivery delta."""
    review = scope["deliveryReview"]
    head = scope["candidateSHA"]
    need(review.get("qualifiedSHA") == I6 and review.get("documentSHA") == X03
         and review.get("candidateSHA") == head and review.get("candidateTree") == scope["candidateTree"]
         and review.get("status") == "PASS" and review.get("independent") is True,
         "Missing independent delivery review for this exact revision")
    git(root, "merge-base", "--is-ancestor", X03, head)
    git(root, "diff", "--exit-code", "--quiet", I6, head, "--", "api", "cmd", "internal",
        "go.mod", "go.sum", "charts", "config", "tests/contract/conformance/platform-v1")
    change = subprocess.check_output(["git", "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                                      "--binary", "--full-index", X03, head], cwd=root)
    need(change and digest(change) == review["diffSHA256"], "Unreviewed changes after Document")
    keys = ("qualificationReportSHA256", "documentReportSHA256", "deliveryReportSHA256")
    need(len({review[k] for k in keys}) == len(keys), "Require separate independent reports")
    for key in keys:
        need(evidence_file(folder, review[key]).stat().st_size > 0, "Empty review evidence")


def scope_check(scope, version, source):
    need(VERSION.fullmatch(version), "Invalid exact release version")
    need(scope.get("schema") == 1 and scope.get("status") == "approved" and scope.get("gate") == "G1"
         and scope.get("version") == version and all(scope.get(k) == v for k, v in source.items()),
         "G1 scope does not approve this exact candidate")
    if "cliPlatforms" in scope:
        plugin["platforms"](scope)
    previous = scope.get("previousVersion", "")
    need(VERSION.fullmatch(previous) and previous != version, "Exact previous release baseline required")
    need(scope.get("distributionModel") == "free-self-hosted-no-linked-paid-service-support",
         "Changed distribution model needs independent legal review")
    if is_native(version):
        need(previous == ("v0.8.7" if version == "v0.9.0" else "v0.8.5") and set(plugin["platforms"](scope)) == plugin["SUPPORTED"]
             and scope.get("platforms") == ["linux/amd64", "linux/arm64"]
             and scope.get("cloudScope", {}).get("decision") == "out-of-scope",
             "Native distribution requires six CLI targets, both Linux platforms and Kind-only G1")
    cases = scope["qualification"]
    need(isinstance(cases, list) and cases, "No approved qualification cases")
    if version == "v0.9.0":
        need(len(cases) == 4 and all(c["event"] == "push" and c["environment"] == "Kind" for c in cases),
             "Require all four original Kind jobs and the independent delivery delta")
    keys = set()
    groups = set()
    native_cases = set()
    for case in cases:
        key = case["id"]
        group = (case["environment"], case["engine"], case["tool"])
        local = case["event"] == "local"
        if local:
            need(group[:2] == ("Kind", "tekton") and SHA.fullmatch(case["testedSHA"])
                 and HASH.fullmatch(case["reportSHA256"]) and case["scenarios"]
                 and len(set(case["scenarios"])) == len(case["scenarios"])
                 and all(ID.fullmatch(n) for n in case["scenarios"]), "Invalid local Kind scope")
        retained = (version == "v0.9.0" and group[0] == "Kind" and case["event"] == "push"
                    and case["branch"] == "dev/v0.9.0" and case.get("testedSHA") == I6
                    and case["jobName"] == f"kind (history, {group[1]}, {group[2]})"
                    and case.get("runID") == 52899772191 and case.get("runAttempt") == 1)
        hosted = (version == "v0.8.7" and group[0] == "Kind" and case["event"] == "push"
                  and case["branch"] == "test/release-homologation"
                  and case["jobName"] == f"integration ({group[1]}/{group[2]})"
                  and scope.get("sourceRun") == 52619877286 and scope.get("sourceAttempt") == 1
                  and HASH.fullmatch(scope.get("sourceDecisionSHA256", "")))
        need(ID.fullmatch(key) and key not in keys and group[0] in ENVIRONMENTS
             and group[1] in ENGINES and group[2] in TOOLS
             and BRANCH.fullmatch(case["branch"]) and ".." not in case["branch"]
             and (retained or hosted or local or case["event"] == "workflow_dispatch" or (group[0] == "Kind" and case["event"] == "schedule"))
             and (ID.fullmatch(case["caseName"]) if group[0] == "EKS" else isinstance(case["jobName"], str) and 0 < len(case["jobName"]) <= 180),
             "Invalid or duplicate scope case / qualification branch")
        keys.add(key)
        if group[0] == "EKS":
            native = (*group, case["caseName"])
            need(native not in native_cases, "Duplicate native case in approved scope")
            native_cases.add(native)
        groups.add(group)
    # Normal route requires both motors and tools in both environments;
    # scoped historical exceptions remain historical and are not implicit.
    environments = ENVIRONMENTS
    if "cloudScope" in scope:
        cloud = scope["cloudScope"]
        need(cloud.get("decision") == "out-of-scope" and isinstance(cloud.get("reason"), str)
             and cloud["reason"].strip() and cloud.get("providerInputsChanged") is False,
             "An explicit reviewed G1 cloud scope and rationale are required")
        environments = {"Kind"}
    need(groups == {(e, m, t) for e in environments for m in ENGINES for t in TOOLS},
         "Normal qualification must cover both environments, engines and tools")
    acceptance = scope["acceptance"]
    need(isinstance(acceptance, list) and acceptance, "No approved packaged acceptance cases")
    keys = set()
    installed = set()
    upgrades = set()
    for case in acceptance:
        key = case["id"]
        need(ID.fullmatch(key) and key not in keys and case["engine"] in ENGINES
             and case["tool"] in TOOLS and case["mode"] in {"install", "upgrade-rollback"}, "Invalid acceptance scope")
        keys.add(key)
        (installed if case["mode"] == "install" else upgrades).add((case["engine"], case["tool"]))
    need(installed == {(m, t) for m in ENGINES for t in TOOLS}
         and all(("argo", t) in upgrades for t in TOOLS), "Missing install or published-baseline upgrade/rollback")
    return scope


def source_correspondence(root, candidate, tested):
    need(SHA.fullmatch(tested), "Invalid tested source")
    if candidate == tested:
        return
    # Refuse missing commits, renames (checked as delete/add), and any
    # changes outside explicitly recognized harness paths.
    diff = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", candidate, tested], cwd=root)
    for item in diff.split(b"\0"):
        if item:
            name = item.decode()
            need(name.startswith(HARNESS), "Tested source differs outside harness: " + name)


def run_id(value):
    need(type(value) is int and value > 0, "Run/job/attempt IDs must be positive integers")
    return str(value)


def pinned_eks_source(repo_root, harness, source):
    # EKS lab workflows can run from an independent old harness branch
    # while building an explicit separately checked-out product commit.
    # Read the exact immutable workflow used by the run, not branch HEAD.
    workflow = git(repo_root, "show", harness + ":.github/workflows/eks-homologation.yml")
    for key, expected in (("EKS_CANDIDATE_SHA", source["candidateSHA"]),
                          ("EKS_EXPECTED_CANDIDATE_TREE", source["candidateTree"])):
        matches = re.findall(r"^\s*" + key + r":\s*['\"]?([a-f0-9]{40})['\"]?\s*$", workflow, re.M)
        need(matches == [expected], "EKS workflow does not pin the exact frozen product " + key)
    need("path: candidate-source" in workflow and "env.EKS_CANDIDATE_SHA" in workflow
         and "rev-parse HEAD" in workflow and "HEAD^{tree}" in workflow and "EKS_CANDIDATE_DIR" in workflow,
         "EKS separate checkout/identity verification is absent")


@lru_cache(maxsize=64)
def job_log(job_id):
    raw = github_read("actions/jobs/" + run_id(job_id) + "/logs")
    need(len(raw) <= 50 * 1024**2, "Oversized qualification log")
    return raw.decode("utf-8", errors="strict")


def eks_log_proof(raw, row, source, conclusion):
    # Consume only anchored, sanitized harness records from the real job.
    # Ignore command-output PASS text, escaped scripts and cloud identifiers.
    lines = re.sub(r"\x1b\[[0-9;]*m", "", raw).splitlines()
    lines = [re.sub(r"^\d{4}-\d\d-\d\dT\S+Z ", "", line) for line in lines]
    def env(name):
        found = {m.group(1) for line in lines if (m := re.fullmatch(r"  " + name + r": ([a-zA-Z0-9_.:-]+)", line))}
        need(len(found) == 1, "Missing or ambiguous EKS log identity: " + name)
        return next(iter(found))
    operation = env("EKS_OPERATION")
    session = env("EKS_SESSION_ID")
    need(session == row["session"] and env("EKS_TEST_RUN_ID") == str(row["runID"]) + "-" + str(row["runAttempt"])
         and env("EKS_CANDIDATE_SHA") == source["candidateSHA"]
         and env("EKS_EXPECTED_CANDIDATE_TREE") == source["candidateTree"], "EKS log session/run/product identity differs")
    stages = {}
    cases = {}
    starts = {}
    for line in lines:
        stage = re.fullmatch(r"\[eks\] stage=([a-z0-9-]+) status=(PASS|FAIL) elapsed_s=[0-9.]+ exit=([0-9]+)", line)
        if stage:
            key, status, code = stage.groups()
            stages.setdefault(key, []).append((status, code))
        case = re.fullmatch(r"\[eks\] engine=(terraform|tofu) case=([a-z0-9-]+) status=(START|PASS|FAIL|NOT_RUN)(?: elapsed_s=[0-9.]+| reason=earlier-stage-failed)?", line)
        if case:
            tool, name, status = case.groups()
            key = (tool, name)
            if status == "START":
                starts[key] = starts.get(key, 0) + 1
            else:
                cases.setdefault(key, []).append(status)
    def passed_stage(name):
        return stages.get(name) == [("PASS", "0")]
    proof = dict(source, schema=1, runID=row["runID"], runAttempt=row["runAttempt"], jobID=row["jobID"],
                 harnessSHA=row.get("harnessSHA", row["testedSHA"]), branch=row["branch"], event=row["event"],
                 session=session, operation=operation, conclusion=conclusion)
    if row.get("cleanupOperation"):
        need(operation == "down" and conclusion == "success" and all(passed_stage(n) for n in
             ("verify-session", "verify-cluster-absent", "cleanup-transient-workspace")),
             "No proven EKS down/absence/workspace cleanup")
        owned = passed_stage("verify-owned-compute-network-absent")
        if owned:
            need(all(passed_stage(n) for n in ("inventory-owned-resources", "cloudformation-delete",
                                                "cloudformation-wait-delete")), "Missing live inventory or deletion")
        archived = passed_stage("verify-archived-vpc-gateway-tagged-volumes")
        need(owned != archived and not any(status != "PASS" or code != "0" for values in stages.values()
                                          for status, code in values), "Down ownership/absence evidence incomplete")
        return dict(proof, status="PASS", cleanupComplete=True,
                    inventoryMode="owned" if owned else "archived-narrower")
    need(operation == "test", "Case evidence is not from an EKS test operation")
    suite, tool = env("EKS_TEST_SUITE"), env("EKS_TEST_ENGINE")
    # Execution motor is explicitly selected by the lab suite, not
    # Terraform/OpenTofu's tool label. Unknown suites fail closed.
    tekton = {"tekton", "tekton-native", "tekton-tail", "tekton-apply", "tekton-requests"}
    argo = {"full", "smoke", "pipelines", "regression", "interruption", "adoption", "terminal", "supersession",
            "apply-interruption", "policy-gate", "reconciliation-triggers", "rfc", "operations", "impact",
            "window", "day2", "observability"}
    need(suite in tekton | argo and row["engine"] == ("tekton" if suite in tekton else "argo")
         and row["tool"] == tool, "EKS suite/tool does not identify the requested engine")
    key = (tool, row["caseName"])
    need(row["caseName"] not in ("setup", "cleanup") and starts.get(key) == 1 and cases.get(key) == ["PASS"]
         and starts.get((tool, "setup")) == 1 and cases.get((tool, "setup")) == ["PASS"]
         and starts.get((tool, "cleanup")) == 1 and cases.get((tool, "cleanup")) == ["PASS"]
         and passed_stage("restore-private-endpoint"), "Missing, duplicate, non-passing case or cleanup")
    need(all(len(v) == 1 for v in cases.values()), "Ambiguous case terminal records")
    failed = sorted(name for (binary, name), values in cases.items() if binary == tool and values == ["FAIL"])
    need(not any(name in ("setup", "cleanup") for name in failed), "Setup/cleanup failed")
    if conclusion == "failure":
        need(failed and row["caseName"] not in failed
             and len(stages.get("suite-" + tool, [])) == 1
             and stages["suite-" + tool][0][0] == "FAIL" and stages["suite-" + tool][0][1] != "0"
             and all(st == "PASS" and code == "0" for name, values in stages.items() if name != "suite-" + tool
                     for st, code in values), "Overall failure is not isolated to other suite cases")
    else:
        need(conclusion == "success" and not failed and passed_stage("suite-" + tool),
             "EKS successful suite lacks unambiguous success")
    return dict(proof, engine=row["engine"], tool=tool, caseName=row["caseName"], suite=suite,
                status="PASS", cleanupComplete=True, failedOtherCases=failed)


def verified_job(repo_root, row, source, api=gh, source_check=source_correspondence, eks_pin=pinned_eks_source,
                 fetch_log=job_log, require_receipt=True):
    harness = row.get("harnessSHA", row["testedSHA"])
    need(SHA.fullmatch(harness) and SHA.fullmatch(row["testedSHA"]), "Invalid harness/product identity")
    run = api("actions/runs/" + run_id(row["runID"]))
    expected_path = ".github/workflows/iacstack-kind-e2e.yml" if row["environment"] == "Kind" else ".github/workflows/eks-homologation.yml"
    if (row["environment"] == "Kind" and row["event"] == "push" and row["runID"] == 52899772191
            and row["branch"] == "dev/v0.9.0" and harness == I6 == row["testedSHA"]):
        expected_path = ".github/workflows/kind-variants.yml"
    need(run["id"] == row["runID"] and run["run_attempt"] == row["runAttempt"]
         and run.get("repository", {}).get("full_name") == REPO
         and run.get("head_repository", {}).get("full_name") == REPO
         and run["path"].split("@")[0] == expected_path
         and run["head_branch"] == row["branch"] and run["event"] == row["event"]
         and run["status"] == "completed" and run["conclusion"] in ({"success", "failure"} if row["environment"] == "EKS" and not row.get("cleanupOperation") else {"success"})
         and run["head_sha"] == harness, "Missing, failed, stale or untrusted qualification run")
    job = api("actions/jobs/" + run_id(row["jobID"]))
    need(job["id"] == row["jobID"] and job["run_id"] == row["runID"] and job.get("run_attempt") == row["runAttempt"]
         and job["head_sha"] == harness and job["name"] == row["jobName"]
         and job["status"] == "completed" and job["conclusion"] == run["conclusion"],
         "Qualification job does not belong to the successful run/attempt")
    if harness != row["testedSHA"]:
        need(row["environment"] == "EKS" and row["testedSHA"] == source["candidateSHA"],
             "Independent harness source is only allowed with explicit EKS product pin")
        eks_pin(repo_root, harness, source)
    else:
        source_check(repo_root, source["candidateSHA"], row["testedSHA"])
    if row["environment"] == "EKS":
        if run["conclusion"] == "failure":
            failed_steps = [step["name"] for step in job["steps"] if step["conclusion"] not in ("success", "skipped")]
            need(failed_steps == ["Execute requested session operation"], "EKS failed outside the suite operation")
        checkout = [step["conclusion"] for step in job["steps"]
                    if step["name"] == "Verify candidate identity before contacting AWS"]
        required_steps = ["Verify dispatch identity, branch, and inputs",
                          "Store private diagnostics and publish a sanitized status"]
        if row.get("cleanupOperation") and checkout == ["skipped"]:
            # The immutable workflow intentionally does not check out product code
            # during teardown. Still require dispatch, protected role and down proof.
            required_steps.extend(["Verify actual account, session role and protected OIDC trust",
                                   "Execute requested session operation"])
        else:
            need(checkout == ["success"], "EKS candidate checkout not verified")
        for required in required_steps:
            need(sum(step["name"] == required and step["conclusion"] == "success" for step in job["steps"]) == 1,
                 "EKS identity/sanitized status step not successful")
        proof = eks_log_proof(fetch_log(row["jobID"]), row, source, run["conclusion"])
        if checkout == ["skipped"]:
            need(proof["operation"] == "down" and proof["inventoryMode"] == "owned",
                 "Skipped product checkout requires exact owned teardown")
        if require_receipt:
            need(row["reportSHA256"] == digest(encode(proof)), "EKS report differs from direct real job proof")
        return proof
    return None


def rows_exact(rows, expected, keys):
    need(isinstance(rows, list), "Evidence rows missing")
    indexed = {}
    for row in rows:
        key = row["id"]
        need(key not in indexed and key in expected, "Unexpected or duplicate evidence case")
        need(all(row[k] == expected[key][k] for k in keys), "Evidence case scope differs")
        need(row.get("status") == "PASS" and row.get("assertionsComplete") is True
             and row.get("cleanupComplete") is True, "Case failed, incomplete or cleanup unproved")
        indexed[key] = row
    need(set(indexed) == set(expected), "Required case is missing")
    return indexed


def local_kind(folder, repo_root, approved, row, source):
    # The approved scope on trusted main pins the exact private receipt bytes.
    need(approved["environment"] == "Kind" and approved["engine"] == "tekton"
         and row["testedSHA"] == approved["testedSHA"] and row["reportSHA256"] == approved["reportSHA256"]
         and "runID" not in row and "jobID" not in row, "Local evidence is not a GitHub job")
    evidence = read(evidence_file(folder, row["reportSHA256"]))
    tested = row["testedSHA"]
    need(evidence["product"].strip() == tested and evidence["tool"] == row["tool"]
         and evidence["engine"] == "tekton" and evidence["schema"] == 1,
         "Local receipt identity mismatch")
    # Functional equivalence only. Distribution always uses the exact packaged candidate.
    changed = git(repo_root, "diff", "--no-renames", "--name-only", "-z", tested, source["candidateSHA"])
    chart = "charts/iacstack-controller/Chart.yaml"
    for path in filter(None, changed.split("\0")):
        if path == chart:
            def non_version(rev):
                return [ln for ln in git(repo_root, "show", rev + ":" + chart).splitlines()
                        if not re.fullmatch(r"(description|version|appVersion): [^|>]+", ln)]
            need(non_version(tested) == non_version(source["candidateSHA"]), "Helm contract differs")
        else:
            need(path.startswith(HARNESS) or path in {"README.md", "CHANGELOG.md"} or
                 (path.startswith("website/content/docs/") and path.endswith(".md")),
                 "Local evidence has a different product input: " + path)
    cluster = evidence["cluster"]
    need(re.fullmatch(r"[a-z0-9-]+", cluster) and
         'Deleted nodes: ["' + cluster + '-control-plane"]' in evidence["cleanup"].splitlines(),
         "No local cluster cleanup receipt")
    runs = evidence["native"]
    kinds = {task["kind"] for run in runs for task in run["children"]}
    need(runs and all(run["uid"] for run in runs) and {"TaskRun", "CustomRun"} <= kinds,
         "No native Tekton child evidence")
    need(set(evidence["cases"]) == set(approved["scenarios"]), "Local case scope differs")
    for name, line in evidence["cases"].items():
        need(re.fullmatch(r"PASS " + re.escape(row["tool"] + " " + name) + r" [0-9]+(?:\.[0-9]+)?", line),
             "Local Kind passing record missing or mismatched")


def qualification(report, scope, source, repo_root, verify=verified_job, folder=None):
    need(report.get("schema") == 1 and all(report.get(k) == v for k, v in source.items()),
         "Qualification is for a different candidate")
    if scope.get("version") == "v0.9.0":
        check_delivery_delta(repo_root, scope, folder)
    rows = rows_exact(report["cases"], {c["id"]: c for c in scope["qualification"]}, ("environment", "engine", "tool", "branch", "event"))
    for row in rows.values():
        approved = next(c for c in scope["qualification"] if c["id"] == row["id"])
        field = "caseName" if row["environment"] == "EKS" else "jobName"
        need(row[field] == approved[field], "Case does not match approved native name/job")
        need(HASH.fullmatch(row["reportSHA256"]), "Missing actual case report digest")
        if scope.get("version") == "v0.9.0" and approved["event"] == "push":
            need(all(approved[key] == row[key] for key in
                     ("testedSHA", "runID", "runAttempt", "jobID", "reportSHA256"))
                 and row["testedSHA"] == I6 and row.get("harnessSHA", I6) == I6,
                 "Wrong original Kind evidence")
            verify(repo_root, row, {"candidateSHA": I6})
        elif approved["event"] == "local":
            local_kind(folder, repo_root, approved, row, source)
        else:
            verify(repo_root, row, source)
    # EKS teardown is a separate successful run/receipt, not inferred from
    # successful tests or count of cases. One cleanup required per named session.
    sessions = {r["session"] for r in rows.values() if r["environment"] == "EKS"}
    need((sessions or scope.get("cloudScope", {}).get("decision") == "out-of-scope") and all(ID.fullmatch(s) for s in sessions), "Missing EKS session identity")
    actual = set()
    for row in report["eksCleanup"]:
        need(row["session"] in sessions and row["session"] not in actual
             and row["branch"] in {r["branch"] for r in rows.values() if r["environment"] == "EKS" and r["session"] == row["session"]}
             and row["event"] == "workflow_dispatch"
             and row["status"] == "PASS" and row["cleanupComplete"] is True
             and HASH.fullmatch(row["reportSHA256"]), "EKS session cleanup not established")
        verify(repo_root, dict(row, environment="EKS", cleanupOperation=True), source)
        actual.add(row["session"])
    need(sessions == actual, "EKS session is missing cleanup evidence")
    return report


def materialize_eks(args, scope, source):
    # Selection identifies runs/jobs only; status, candidate, session, motor,
    # test outcome and per-case proof come from their actual GH metadata/logs.
    selection = read(args.private / "eks-selection.json")
    expected = {c["id"]: c for c in scope["qualification"] if c["environment"] == "EKS"}
    known = set()
    receipts = []
    reports = args.private / "reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    need(not reports.is_symlink() and reports.resolve().is_relative_to(args.private), "Private reports folder invalid")
    def materialize(item, approved=None):
        run = gh("actions/runs/" + run_id(item["runID"]))
        log = job_log(item["jobID"])
        session_values = set(re.findall(r"^\S+   EKS_SESSION_ID: ([a-z0-9-]+)\s*$", log, re.M))
        need(len(session_values) == 1, "Actual EKS session identity missing or ambiguous")
        row = dict(approved or {}, runID=item["runID"], jobID=item["jobID"], runAttempt=run["run_attempt"],
                   jobName="session", testedSHA=source["candidateSHA"], harnessSHA=run["head_sha"],
                   session=next(iter(session_values)), environment="EKS",
                   branch=run["head_branch"], event=run["event"])
        if approved is not None:
            need(row["branch"] == approved["branch"] and row["event"] == approved["event"], "Selection is outside approved scope")
        else:
            need(row["branch"] in {c["branch"] for c in expected.values()} and row["event"] == "workflow_dispatch",
                 "Teardown selection outside approved EKS branch")
            row["cleanupOperation"] = True
        proof = verified_job(args.candidate, row, source, require_receipt=False)
        encoded = encode(proof)
        checksum = digest(encoded)
        report = reports / checksum
        if report.exists():
            need(report.read_bytes() == encoded and not report.is_symlink(), "Existing receipt conflicts")
        else:
            write(report, proof)
        row.update(status="PASS", assertionsComplete=True, cleanupComplete=True, reportSHA256=checksum)
        return row
    for item in selection["cases"]:
        key = item["id"]
        need(key in expected and key not in known, "Unexpected or duplicate selected EKS case")
        receipts.append(materialize(item, expected[key]))
        known.add(key)
    need(known == set(expected), "EKS selection is incomplete")
    cleanup = [materialize(item) for item in selection["eksCleanup"]]
    kind = read(args.private / "qualification-kind.json")
    need(kind.get("schema") == 1 and all(kind.get(k) == v for k, v in source.items()), "Kind receipt for wrong candidate")
    report = dict(source, schema=1, cases=kind["cases"] + receipts, eksCleanup=cleanup)
    qualification(report, scope, source, args.candidate, folder=args.private)
    verify_reports(args.private, report, scope)
    write(args.private / "qualification.json", report)
    print("PASS: assembled actual EKS case and down proofs with approved Kind receipts; no test rerun")


def evidence_file(folder, checksum):
    need(HASH.fullmatch(checksum), "Invalid evidence digest")
    path = folder / "reports" / checksum
    need(path.resolve().is_relative_to(folder) and sha(path) == checksum, "Missing or changed actual private report")
    return path


def verify_reports(folder, report, scope):
    for row in report["cases"] + report["eksCleanup"]:
        evidence_file(folder, row["reportSHA256"])


def check_scan_platform(bundle, arch, scan, raw, manifest):
    record = read(bundle / "native" / arch / "controller-inventory.json")
    need(scan["platform"] == record["platform"] == "linux/" + arch
         and raw["Metadata"]["ImageID"] == record["config"]
         and scan["digest"] == manifest["digests"]["controller"]
         and scan["status"] == "PASS" and scan["critical"] == scan["highFixable"] == 0,
         "Controller scan does not match the staged native image or failed its threshold")


def validate_security_reports(folder, security, manifest=None):
    evidence_file(folder, security["codeReportSHA256"])
    scans = list(security["images"].values())
    if manifest and is_native(manifest["version"]):
        scans.append(security["controllerArm64"])
        for arch, scan in zip(CPUS, (security["images"]["controller"], security["controllerArm64"])):
            raw = read(evidence_file(folder, scan["reportSHA256"]))
            check_scan_platform(folder / "bundle", arch, scan, raw, manifest)
    for scan in scans:
        path = evidence_file(folder, scan["reportSHA256"])
        # Require actual Trivy JSON and verify counts instead of relying
        # exclusively on the producer's asserted PASS.
        raw = read(path)
        need(raw.get("SchemaVersion") == 2 and isinstance(raw.get("Results"), list)
             and raw["Results"], "Missing scanner results")
        critical = high_fixable = 0
        for result in raw["Results"]:
            vulnerabilities = result.get("Vulnerabilities", []) or []
            need(isinstance(vulnerabilities, list), "Invalid vulnerabilities")
            for vuln in vulnerabilities:
                critical += vuln["Severity"] == "CRITICAL"
                high_fixable += vuln["Severity"] == "HIGH" and bool(vuln.get("FixedVersion"))
        need(critical == scan["critical"] and high_fixable == scan["highFixable"],
             "Exact artifact scanner findings differ from reported counts")


def legal_inputs(root):
    # Compare only durable license/build/dependency and tracked input facts.
    # Final artifact inventory still checked by the existing verifier; this
    # is not an authorization for any new binary.
    names = git(root, "ls-files", "-z").split("\0")
    selected = {}
    for name in names:
        if name and (name in {"LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "go.mod", "go.sum", "Dockerfile",
                             "website/package-lock.json"} or name.startswith(("LICENSES/", "licensing/"))
                         and not name.startswith(("licensing/artifact-reviews/", "licensing/release-scopes/"))
                         and name != "licensing/source-only-publication-policy.json"):
            selected[name] = sha(root / name)
    need(all(k in selected for k in ("LICENSE", "NOTICE", "go.mod", "go.sum", "Dockerfile",
                                    "licensing/release-review.json", "licensing/upstream-source-index.json")),
         "Required license/dependency inputs missing")
    return selected


def inventory(bundle):
    need(bundle.is_dir() and not bundle.is_symlink(), "Private bundle missing")
    rows = []
    for path in sorted(bundle.rglob("*")):
        need(not path.is_symlink() and (path.is_dir() or path.is_file()), "Linked or nonregular bundle member")
        if path.is_file():
            need(path.stat().st_nlink == 1, "Hardlinked bundle member")
            rows.append(dict(path=path.relative_to(bundle).as_posix(), bytes=path.stat().st_size, sha256=sha(path)))
    need(rows, "Empty release bundle")
    return rows


def manifest_check(manifest, version, source):
    need(manifest["version"] == version and manifest["source_sha"] == source["candidateSHA"]
         and manifest["source_tree"] == source["candidateTree"]
         and set(manifest["digests"]) == targets_for(version)
         and all(re.fullmatch(r"sha256:[a-f0-9]{64}", d) for d in manifest["digests"].values())
         and all(HASH.fullmatch(manifest[key]) for key in ("chart_archive_sha256", "source_archive_sha256"))
         and re.fullmatch(r"sha256:[a-f0-9]{64}", manifest["source_oci_digest"])
         and HASH.fullmatch(manifest["upstream_sources"]["sha256"])
         and HASH.fullmatch(manifest["upstream_sources"]["source_index_sha256"]),
         "Artifact manifest lacks exact version, source or digest identity")


def packet_checks(accept, security, docs, scope, source, manifest, manifest_sha):
    common = dict(source, version=manifest["version"], manifestSHA256=manifest_sha)
    for record in (accept, security, docs):
        need(record.get("schema") == 1 and all(record.get(k) == v for k, v in common.items())
             and record.get("status") == "PASS", "Stale, failed or incorrectly bound release receipt")
    rows = rows_exact(accept["cases"], {c["id"]: c for c in scope["acceptance"]}, ("engine", "tool", "mode"))
    for row in rows.values():
        need(row.get("digests") == manifest["digests"] and HASH.fullmatch(row["reportSHA256"]),
             "Packaged acceptance is not bound to actual artifact digests/report")
        if row["mode"] == "upgrade-rollback":
            need(row["previousVersion"] == scope["previousVersion"] and row.get("identityPreserved") is True
                 and row.get("rollbackComplete") is True, "Published baseline upgrade/rollback unproved")
    targets = set(scope.get("securityTargets", ["controller"]))
    need("controller" in targets and targets <= targets_for(manifest["version"]) - {"chart"}
         and targets <= set(security["images"]) <= targets_for(manifest["version"]) - {"chart"} and security.get("codeStatus") == "PASS"
         and HASH.fullmatch(security["codeReportSHA256"]), "Missing security scope or code report")
    for target, scan in security["images"].items():
        need(scan["digest"] == manifest["digests"][target]
             and scan["status"] in ({"PASS"} if target in targets else {"PASS", "REVIEW"})
             and type(scan["critical"]) is int and scan["critical"] >= 0
             and type(scan["highFixable"]) is int and scan["highFixable"] >= 0
             and (target not in targets or (scan["critical"] == 0 and scan["highFixable"] == 0))
             and HASH.fullmatch(scan["reportSHA256"]), "Image security proof is incomplete or failed")
    need(docs.get("languages") == ["en", "pt-br"] and docs.get("contractReviewed") is True
         and docs.get("upgradeReviewed") is True and HASH.fullmatch(docs["reportSHA256"]),
         "Documentation handoff incomplete")


def packet_producer(run_id_value, control, approved_at, api=gh):
    run = api("actions/runs/" + run_id(run_id_value))
    need(run["id"] == run_id_value and run["path"] == ".github/workflows/release.yml"
         and run["event"] == "workflow_dispatch" and run["head_branch"] == "main" and run["head_sha"] == control
         and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO
         and run["run_attempt"] == 1 and run["status"] == "completed" and run["conclusion"] == "success",
         "Missing successful private packet job")
    jobs = api("actions/runs/" + run_id(run_id_value) + "/attempts/1/jobs")["jobs"]
    job, = [j for j in jobs if j["name"] == "Private release / packet" and j["conclusion"] == "success"]
    need(datetime.fromisoformat(job["completed_at"].replace("Z", "+00:00")) <=
         datetime.fromisoformat(approved_at.replace("Z", "+00:00")), "Decision predates the review packet")


def review_check(review, packet_hash, packet):
    if packet["version"] == "v0.9.0":
        need(set(packet.get("digests", {})) == targets_for(packet["version"])
             and all(HASH.fullmatch(packet.get(k, "")) for k in
                     ("chartArchiveSHA256", "kubectlInventorySHA256", "sourceArchiveSHA256", "sourceIndexSHA256"))
             and packet.get("cliAssets") and packet.get("nativeAcceptance") and packet.get("packetRunID"),
             "Incomplete private packet")
        need(review.get("packet") == packet and digest(encode(packet)) == packet_hash
             and review.get("artifactRightsApproved") is True and review.get("kubectlReviewed") is True
             and review.get("terraformUseReviewed") is True and review.get("humanApproval") is True
             and all(isinstance(review.get(k), str) and review[k].strip()
                     for k in ("approvedBy", "decisionReference", "rightsReviewReference", "approvedAt")),
             "Missing human or artifact-specific rights approval of exact 0.9.0 packet")
        when = datetime.fromisoformat(review["approvedAt"].replace("Z", "+00:00"))
        need(when.tzinfo is not None and when <= datetime.now(timezone.utc),
             "Approval must include an actual timestamp and offset")
    if "cliAssets" in packet:
        need(review.get("standaloneCLIReviewed") is True, "G2 must include the standalone plugin and its notices")
    need(review.get("schema") == 1 and review.get("gate") == "G2"
         and review.get("status") == "approved" and review.get("unresolved") == []
         and review.get("packetSHA256") == packet_hash
         and all(review.get(k) == packet[k] for k in ("version", "candidateSHA", "candidateTree",
                                                     "manifestSHA256", "bundleIndexSHA256", "scopeSHA256"))
         and review.get("legalInputsReviewed") is True and review.get("actualPayloadAndNoticesReviewed") is True
         and review.get("applicableUpstreamSourceVerified") is True
         and review.get("distributionModelUnchanged") is True
         and review.get("qualificationReviewed") is True and review.get("acceptanceReviewed") is True
         and review.get("securityReviewed") is True and review.get("documentationReviewed") is True
         and review.get("approveSourceThenBinary") is True,
         "G2 missing, unresolved, wrong candidate/digest or wrong distribution scope")


def cpu():
    arch = os.environ["ARCH"]
    need(arch in CPUS and platform.system() == "Linux" and
         (platform.machine(), os.environ.get("RUNNER_ARCH")) ==
         {"amd64": ("x86_64", "X64"), "arm64": ("aarch64", "ARM64")}[arch], "Native host required")
    return arch


def native_identity(path, source, scope_hash, version):
    names = targets_for(version) - {"chart"}
    return dict(source, platform="linux/" + path.name, scopeSHA256=scope_hash,
                controlPlaneSHA=git(CONTROL, "rev-parse", "HEAD"),
                producerRunID=int(os.environ["GITHUB_RUN_ID"]),
                producerAttempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
                indexes={t: read(path / t / "index.json")["manifests"][0]["digest"] for t in names},
                inventories={t: sha(path / (t + "-inventory.json")) for t in names})


def native_stage(args, source, scope_hash):
    arch = cpu()
    need(is_native(args.version) and os.environ["GITHUB_JOB"] == "native"
         and os.environ["GITHUB_WORKFLOW_REF"] == REPO + "/.github/workflows/release.yml@refs/heads/main"
         and not (args.private / "bundle").exists(), "Protected native stage only")
    base = args.private / "native"
    base.mkdir(mode=0o700, exist_ok=True)
    path = private_dir(base) / arch
    path.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory() as auth:
        env = {k: v for k,v in os.environ.items() if k not in
               ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG", "ORAS_REGISTRY_CONFIG")}
        env.update(VERSION=args.version, GITHUB_SHA=source["candidateSHA"], DOCKER_CONFIG=auth, RUNNER_TEMP=str(path))
        with (args.private / ("native-" + arch + ".log")).open("xb") as log:
            subprocess.run(["bash", ".github/ci/native-086.sh"], env=env, cwd=args.candidate,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
    write(path / "producer.json", native_identity(path, source, scope_hash, args.version))


def native_accept(args, arch, source, env, receipt, scope, chart):
    folder = args.private
    bundle = folder / "bundle"
    path = bundle / "kubectl-plugin" / plugin["filename"](args.version, "linux/" + arch)
    producer = read(folder / "producer.json")
    plugin["verify_archive"](path, scope, "linux/" + arch, producer["producerRunID"], producer["producerAttempt"])
    with tempfile.TemporaryDirectory(dir=folder) as work:
        out = Path(work)
        env.update(VERSION=args.version, ARCH=arch, GITHUB_SHA=source["candidateSHA"], RUNNER_TEMP=work)
        with zipfile.ZipFile(path) as archive:
            binary = out / "kubectl-iacstack"
            binary.write_bytes(archive.read(binary.name))
            binary.chmod(0o700)
        shutil.copyfile(chart, out / chart.name)
        shutil.copyfile(folder.parents[1] / "tools/argo-workflows-2.0.20.tgz", out / "argo.tgz")
        with tempfile.NamedTemporaryFile(dir=folder, delete=False, prefix="accept-" + arch) as log:
            for command in (["bash", ".github/ci/native-086.sh", "accept"],
                            [sys.executable, "-Bu", "tests/release/native_086.py", "offline"],
                            [sys.executable, "-Bu", "tests/release/native_086.py", "kind"]):
                subprocess.run(command, env=env, cwd=args.candidate, check=True,
                               stdout=log, stderr=subprocess.STDOUT)
        plugin_sha = sha(binary)
    reports = folder / "reports"
    reports.mkdir(mode=0o700, exist_ok=True)
    need(not reports.is_symlink(), "Linked reports")
    key = sha(Path(log.name))
    dest = reports / key
    if not dest.exists():
        shutil.copyfile(log.name, dest)
    need(sha(dest) == key, "Changed native evidence")
    receipt.update(platform="linux/" + arch, nativeReportSHA256=key,
                   pluginSHA256=plugin_sha, pluginArchiveSHA256=sha(path),
                   acceptanceRunID=int(env["GITHUB_RUN_ID"]), acceptanceAttempt=int(env["GITHUB_RUN_ATTEMPT"]))


def verify_native_acceptance(folder, manifest, source):
    result = {}
    for arch in CPUS:
        path = folder / ("acceptance-inputs.json" if arch == "amd64" else "acceptance-inputs-arm64.json")
        data = read(path)
        need(data["platform"] == "linux/" + arch and data["version"] == manifest["version"] and is_native(data["version"])
             and all(data[k] == v for k,v in source.items())
             and data["manifestSHA256"] == sha(folder / "bundle/manifest.json")
             and data["chartSHA256"] == manifest["chart_archive_sha256"], "Stale native acceptance")
        archive = folder / "bundle/kubectl-plugin" / plugin["filename"](manifest["version"], "linux/" + arch)
        need(data["pluginArchiveSHA256"] == sha(archive), "Native CLI archive mismatch")
        with zipfile.ZipFile(archive) as z:
            need(data["pluginSHA256"] == digest(z.read("kubectl-iacstack")), "Wrong native plugin")
        evidence_file(folder, data["nativeReportSHA256"])
        run = gh("actions/runs/" + run_id(data["acceptanceRunID"]))
        need(run["path"] == ".github/workflows/release.yml" and run["event"] == "workflow_dispatch"
             and run["head_branch"] == "main" and run["repository"]["full_name"] == REPO
             and run["head_sha"] == read(folder / "producer.json")["controlPlaneSHA"]
             and run["conclusion"] == "success", "Native acceptance workflow failed")
        jobs = gh("actions/runs/" + run_id(data["acceptanceRunID"]) + "/attempts/" +
                  run_id(data["acceptanceAttempt"]) + "/jobs")["jobs"]
        need(any(j["name"] == "Private release / prepare-acceptance / " + arch and j["conclusion"] == "success"
                 for j in jobs), "Native acceptance job missing")
        for name in targets_for(manifest["version"]) - {"chart"}:
            image = data["images"][name]
            need(image["digest"] == manifest["digests"][name] and image["config"] ==
                 linux_image_config(folder / "bundle" / name, image["digest"], arch), "Native config mismatch")
            if name != "controller":
                record = read(folder / "bundle/native" / arch / (name + "-inventory.json"))
                need(data["cliSHA256"] == record["binaries"]["usr/local/bin/iacstack"], "Runner CLI mismatch")
        result[arch] = sha(path)
    return result


def stage(args, scope, source, scope_hash, report):
    need(os.environ.get("GITHUB_WORKFLOW_REF") == REPO + "/.github/workflows/release.yml@refs/heads/main",
         "Stage through the protected GitHub Actions release workflow")
    plugin["platforms"](scope)  # Validate G1 before writing any candidate bytes.
    bundle = args.private / "bundle"
    need(not bundle.exists(), "Existing candidate: reuse exact artifact, never rebuild over it")
    need(not (args.private / "producer.json").exists(), "Existing producer receipt")
    # Private staging must be deliberately configured by operator. Packaging
    # never receives a GitHub or registry publication credential.
    env = {k: v for k, v in os.environ.items() if k not in
           {"GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG", "ORAS_REGISTRY_CONFIG", "DOCKER_CONFIG"}}
    # Empty local auth config; do not inherit an ambient registry login.
    auth = args.private / "empty-docker-auth"
    auth.mkdir(mode=0o700)
    (auth / "config.json").write_text('{"auths":{}}')
    env["DOCKER_CONFIG"] = str(auth)
    env.update(VERSION=args.version, BUNDLE=str(bundle), IACSTACK_PRODUCT_SHA=source["candidateSHA"],
               GITHUB_SHA=git(CONTROL, "rev-parse", "HEAD"),
               GITHUB_WORKFLOW_SHA=git(CONTROL, "rev-parse", "HEAD"),
               GITHUB_REPOSITORY=REPO, GITHUB_SERVER_URL="https://github.com",
               GITHUB_STEP_SUMMARY=str(args.private / "private-summary.md"),
               EVIDENCE_RUN_ID=str(next(row["runID"] for row in report["cases"] if row["environment"] == "Kind" and row["event"] != "local")))
    if is_native(args.version):
        base = private_dir(args.private / "native")
        env["IACSTACK_NATIVE"] = str(base)
        for arch in CPUS:
            part = private_dir(base / arch)
            record = read(part / "producer.json")
            need(record == native_identity(part, source, scope_hash, args.version), "Mixed or changed native build attempts")
    with (args.private / "private-package.log").open("xb") as log:
        subprocess.run(["bash", str(args.candidate / ".github/ci/release-bundle.sh"), "package"],
                       cwd=args.candidate, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    plugin["package"](args.candidate, bundle, scope, env)
    manifest = read(bundle / "manifest.json")
    manifest_check(manifest, args.version, source)
    write(args.private / "bundle-index.json", {"schema": 1, "files": inventory(bundle)})
    write(args.private / "producer.json", dict(source, schema=1, version=args.version,
          controlPlaneSHA=env["GITHUB_SHA"], scopeSHA256=scope_hash,
          producerRunID=int(os.environ["GITHUB_RUN_ID"]), producerAttempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
          qualificationSHA256=sha(args.private / "qualification.json"), manifestSHA256=sha(bundle / "manifest.json"),
          bundleIndexSHA256=sha(args.private / "bundle-index.json"), legalInputs=legal_inputs(args.candidate)))
    print("Private candidate staged. No publication; retain directory; use packet after acceptance.")


def staged_inputs(args, source, scope_hash):
    folder, bundle = args.private, args.private / "bundle"
    manifest = read(bundle / "manifest.json")
    manifest_check(manifest, args.version, source)
    producer = read(folder / "producer.json")
    need(producer.get("scopeSHA256") == scope_hash and producer.get("manifestSHA256") == sha(bundle / "manifest.json")
         and producer.get("bundleIndexSHA256") == sha(folder / "bundle-index.json")
         and read(folder / "bundle-index.json") == {"schema": 1, "files": inventory(bundle)},
         "Staged acceptance input does not match original producer")
    return bundle, manifest


def linux_image_config(bundle, digest_value, arch="amd64"):
    need(arch in CPUS, "Invalid Linux architecture")
    def blob(value):
        need(re.fullmatch(r"sha256:[a-f0-9]{64}", value), "Invalid OCI descriptor")
        path = bundle / "blobs/sha256" / value.removeprefix("sha256:")
        need("sha256:" + sha(path) == value, "OCI descriptor bytes differ")
        return read(path)
    top = blob(digest_value)
    if "manifests" in top:
        matches = [m for m in top["manifests"] if m.get("platform", {}).get("os") == "linux" and m.get("platform", {}).get("architecture") == arch]
        need(len(matches) == 1, "Missing or ambiguous Linux image")
        top = blob(matches[0]["digest"])
    config = top["config"]["digest"]
    data = blob(config)
    need(data.get("os") == "linux" and data.get("architecture") == arch, "Wrong image platform")
    return config


def crd_inventory(root, candidate, previous, chart):
    """Bind the staged Helm files to G1 and derive both exact CRD name sets."""
    import yaml
    need(SHA.fullmatch(candidate) and VERSION.fullmatch(previous), "Invalid CRD source identity")
    prefix = "iacstack-controller/crds/"

    def inventory(ref):
        tree = ref + ":charts/" + prefix.rstrip("/")
        files = git(root, "ls-tree", "--name-only", tree).splitlines()
        names, contents = set(), {}
        for name in files:
            need(re.fullmatch(r"[a-z0-9-]+\.yaml", name), "Unexpected CRD chart path")
            raw = subprocess.check_output(["git", "show", tree + "/" + name], cwd=root)
            doc = yaml.safe_load(raw)
            key = doc["metadata"]["name"]
            need(doc["apiVersion"] == "apiextensions.k8s.io/v1" and doc["kind"] == "CustomResourceDefinition"
                 and doc["spec"]["group"] == "iacstack.io" and key == doc["spec"]["names"]["plural"] + ".iacstack.io"
                 and key not in names, "Invalid or duplicate CRD identity")
            names.add(key)
            contents[prefix + name] = raw
        need(names, "Missing chart CRDs")
        return sorted(names), contents

    current, expected = inventory(candidate)
    baseline, _ = inventory("refs/tags/" + previous)
    need(set(baseline) <= set(current), "Upgrade would remove a published CRD")
    with tarfile.open(chart, "r:gz") as archive:
        for member in archive:
            if not member.name.startswith(prefix):
                continue
            raw = expected.pop(member.name, None)
            need(raw and member.isfile() and member.size == len(raw) and archive.extractfile(member).read() == raw,
                 "Packaged CRD differs from candidate")
    need(not expected, "Missing packaged CRD")
    return dict(crdNames=current, previousCRDNames=baseline)


def prepare_acceptance(args, source, scope_hash, scope):
    folder = args.private
    bundle, manifest = staged_inputs(args, source, scope_hash)
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")}
    env.update(VERSION=args.version, BUNDLE=str(bundle))
    # Opens only a loopback registry and loads the exact OCI artifacts.
    # No source rebuild, public pull of a candidate, or cloud provision.
    with (folder / "private-acceptance-load.log").open("ab") as log:
        subprocess.run(["bash", str(args.candidate / ".github/ci/release-bundle.sh"), "load-local"],
                       cwd=args.candidate, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    images = {}
    arch = cpu() if is_native(args.version) else "amd64"
    for target in sorted(targets_for(args.version) - {"chart"}):
        image = "iacstack-" + target + ":" + args.version
        info, = json.loads(subprocess.check_output(["docker", "image", "inspect", image], text=True, env=env))
        labels = info["Config"]["Labels"]
        config = linux_image_config(bundle / target, manifest["digests"][target], arch)
        # containerd reports the OCI index ID, classic Docker the config ID.
        index = manifest["digests"][target]
        index_match = info["Id"] == index and (info.get("Descriptor") or {}).get("digest") == index
        need((info["Id"] == config or index_match) and labels.get("org.opencontainers.image.revision") == source["candidateSHA"]
             and labels.get("org.opencontainers.image.version") == args.version, "Loaded image bytes/labels differ")
        images[target] = dict(tag=image, config=config, digest=index, localID=info["Id"])
    # Copy the exact packaged CLI from non-running containers, never build it.
    cli_folder = folder / ("acceptance-cli" if arch == "amd64" else "acceptance-cli-arm64")
    cli_folder.mkdir(mode=0o700, exist_ok=True)
    need(not cli_folder.is_symlink(), "Linked CLI folder")
    for target in sorted(images.keys() - {"controller"}):
        with tempfile.TemporaryDirectory(dir=cli_folder, prefix="inspect-") as temp:
            path = Path(temp) / "iacstack"
            cid = subprocess.check_output(["docker", "create", "--pull", "never", images[target]["localID"]], text=True, env=env).strip()
            try:
                subprocess.run(["docker", "cp", cid + ":/usr/local/bin/iacstack", str(path)], check=True, env=env, stdout=subprocess.DEVNULL)
                checksum = sha(path)
                dest = cli_folder / "iacstack"
                if dest.exists():
                    need(sha(dest) == checksum, "Packaged CLI differs between runners or prior acceptance")
                else:
                    shutil.copyfile(path, dest)
                    dest.chmod(0o700)
            finally:
                subprocess.run(["docker", "rm", cid], check=True, env=env, stdout=subprocess.DEVNULL)
    chart = bundle / ("iacstack-controller-" + args.version[1:] + ".tgz")
    need(sha(chart) == manifest["chart_archive_sha256"], "Packaged chart bytes differ")
    receipt = dict(source, schema=1, version=args.version, manifestSHA256=sha(bundle / "manifest.json"),
                   **crd_inventory(args.candidate, source["candidateSHA"], scope["previousVersion"], chart),
                   cliAssets=plugin["asset_hashes"](bundle, scope),
                   chart=str(chart), chartSHA256=sha(chart), images=images, cli=str(cli_folder / "iacstack"), cliSHA256=sha(cli_folder / "iacstack"))
    if is_native(args.version):
        native_accept(args, arch, source, env, receipt, scope, chart)
    receipt_path = folder / ("acceptance-inputs.json" if arch == "amd64" else "acceptance-inputs-arm64.json")
    if receipt_path.exists():
        need(read(receipt_path) == receipt, "Prepared acceptance inputs differ")
    else:
        write(receipt_path, receipt)
    print("Exact images loaded locally; acceptance inputs: " + str(receipt_path))
    print("No acceptance inferred. Run approved install / upgrade-rollback assertions in a dedicated local Kubernetes environment; save actual receipts.")


def scanner_pin(candidate):
    text = (candidate / ".github/workflows/security.yml").read_text()
    versions = re.findall(r"^\s*TRIVY_VERSION:\s*['\"]?([0-9]+\.[0-9]+\.[0-9]+)['\"]?\s*$", text, re.M)
    hashes = re.findall(r"^\s*TRIVY_SHA256:\s*['\"]?([a-f0-9]{64})['\"]?\s*$", text, re.M)
    need(len(versions) == len(hashes) == 1, "Candidate scanner pin missing or ambiguous")
    return versions[0], hashes[0]


def scan_controller(args, source, scope_hash):
    bundle, manifest = staged_inputs(args, source, scope_hash)
    version, pinned = scanner_pin(args.candidate)
    archive = args.trivy_archive
    need(archive is not None and sha(archive) == pinned, "Supply exact Trivy archive pinned by candidate security workflow")
    folder = args.private
    with tempfile.TemporaryDirectory(dir=folder, prefix="scan-") as temporary:
        root = Path(temporary)
        binary = root / "trivy"
        with tarfile.open(archive, "r:gz") as source_tar:
            members = [m for m in source_tar.getmembers() if m.name == "trivy"]
            need(len(members) == 1 and members[0].isfile() and members[0].size < 200 * 1024**2, "Unexpected pinned scanner archive layout")
            with source_tar.extractfile(members[0]) as src, binary.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        binary.chmod(0o700)
        need(re.search(r"^Version:\s+" + re.escape(version) + r"$",
                       subprocess.check_output([str(binary), "--version"], text=True), re.M), "Scanner pin/version differs")
        for arch in (CPUS if is_native(args.version) else ("amd64",)):
            report = root / (arch + ".json")
            env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")}
            with (folder / "private-security-scan.log").open("ab") as log:
                subprocess.run([str(binary), "image", "--input", str(bundle / "controller"), "--platform", "linux/" + arch,
                                "--scanners", "vuln", "--timeout", "10m", "--format", "json", "--output", str(report)],
                               check=True, env=env, stdout=log, stderr=subprocess.STDOUT)
            raw = read(report)
            need(raw.get("SchemaVersion") == 2 and raw.get("Results"), "Scanner emitted no results")
            vulnerabilities = [v for r in raw["Results"] for v in (r.get("Vulnerabilities") or [])]
            critical = sum(v["Severity"] == "CRITICAL" for v in vulnerabilities)
            high_fixable = sum(v["Severity"] == "HIGH" and bool(v.get("FixedVersion")) for v in vulnerabilities)
            checksum = sha(report)
            reports = folder / "reports"
            reports.mkdir(mode=0o700, exist_ok=True)
            need(not reports.is_symlink(), "Linked private reports")
            target = reports / checksum
            if target.exists():
                need(sha(target) == checksum, "Existing scanner proof differs")
            else:
                shutil.copyfile(report, target)
            receipt = dict(source, schema=1, version=args.version, manifestSHA256=sha(bundle / "manifest.json"),
                           scannerVersion=version, scannerArchiveSHA256=pinned, digest=manifest["digests"]["controller"],
                           status="PASS" if critical == high_fixable == 0 else "FAIL", critical=critical,
                           highFixable=high_fixable, reportSHA256=checksum)
            if is_native(args.version):
                receipt["platform"] = "linux/" + arch
                check_scan_platform(bundle, arch, receipt, raw, manifest)
            write(folder / ("controller-scan-" + checksum + ".json"), receipt)
            need(receipt["status"] == "PASS", "Existing controller vulnerability threshold failed; private report retained")
            print("PASS: exact staged controller scan; combine receipt with actual code-security evidence.")


def check_acceptance_receipts(folder, acceptance, manifest, manifest_sha, source, inventory):
    # Check the same artifacts extracted by prepare-acceptance, not a rebuild.
    inputs = read(folder / "acceptance-inputs.json")
    need(all(inputs.get(k) == inventory[k] for k in ("crdNames", "previousCRDNames")), "Prepared CRDs changed")
    need(all(inputs.get(k) == v for k,v in source.items()) and inputs["manifestSHA256"] == manifest_sha
         and inputs["chartSHA256"] == manifest["chart_archive_sha256"] == sha(folder / "bundle" / ("iacstack-controller-" + manifest["version"][1:] + ".tgz"))
         and inputs["cliSHA256"] == sha(folder / "acceptance-cli/iacstack"), "Prepared package inputs changed")
    for case in acceptance["cases"]:
        proof = read(evidence_file(folder, case["reportSHA256"]))
        need(all(proof[k] == case[k] for k in ("id", "mode", "engine", "tool", "digests"))
             and proof["inputsSHA256"] == sha(folder / "acceptance-inputs.json")
             and proof["digests"] == manifest["digests"] and proof["manifestSHA256"] == manifest_sha,
             "Wrong packaged acceptance identity")
        tool = "runner-terraform" if case["tool"] == "terraform" else "runner-opentofu"
        for target in ("controller", tool):
            entry = inputs["images"][target]
            need(entry["digest"] == manifest["digests"][target]
                 and entry["config"] == linux_image_config(folder / "bundle" / target, entry["digest"])
                 and proof["observedConfigs"][target] == entry["config"], "Image config mismatch")
        current = proof.get("crdUIDs", {})
        need(proof["cliSHA256"] == inputs["cliSHA256"] and proof["chartSHA256"] == inputs["chartSHA256"]
             and proof["ready"] is True and proof["crds"] == len(inventory["crdNames"])
             and isinstance(current, dict) and sorted(current) == inventory["crdNames"]
             and all(isinstance(uid, str) and uid.strip() for uid in current.values())
             and len(set(current.values())) == len(current) and proof["cleanupComplete"] is True
             and proof["exitCode"] == 0, "Installation incomplete")
        if case["mode"] == "upgrade-rollback":
            old = proof["before"]
            previous = proof.get("previousCRDUIDs", {})
            need(proof["previousVersion"] == case["previousVersion"]
                 and proof["previousCRDs"] == len(inventory["previousCRDNames"])
                 and isinstance(previous, dict) and sorted(previous) == inventory["previousCRDNames"]
                 and all(current.get(k) == uid for k, uid in previous.items())
                 and proof.get("rolledBackCRDUIDs") == current == proof.get("restoredCRDUIDs")
                 and old["uid"] and old["lineage"] and HASH.fullmatch(old["stateSHA256"])
                 and old == proof["upgraded"] == proof["rolledBack"] == proof["restored"]
                 and proof["rollbackReady"] is True, "Incomplete packaged rollback")


def plugin_receipts(folder, scope, acceptance):
    assets = plugin["asset_hashes"](folder / "bundle", scope)
    need(read(folder / "acceptance-inputs.json")["cliAssets"] == assets, "Prepared CLI assets changed")
    reports = acceptance.get("cliReports", {})
    need(set(reports) == set(plugin["platforms"](scope)), "Missing native CLI acceptance")
    producer = read(folder / "producer.json")
    for target, checksum in reports.items():
        report = read(evidence_file(folder, checksum))
        name = plugin["filename"](scope["version"], target)
        plugin["verify_archive"](folder / "bundle/kubectl-plugin" / name, scope, target,
                                 producer["producerRunID"], producer["producerAttempt"])
        need(report["version"] == scope["version"] and report["platform"] == target
             and report["assetSHA256"] == assets[name] and report["candidateSHA"] == scope["candidateSHA"]
             and report["status"] == "PASS" and report["pluginDiscovered"] is True
             and report["helpVerified"] is True and report["versionVerified"] is True
             and report["cleanInstall"] is True, "Standalone CLI acceptance failed or stale")
    return assets


def packet(args, scope, source, scope_hash):
    folder, bundle = args.private, args.private / "bundle"
    manifest = read(bundle / "manifest.json")
    manifest_check(manifest, args.version, source)
    manifest_sha = sha(bundle / "manifest.json")
    index = read(folder / "bundle-index.json")
    need(index == {"schema": 1, "files": inventory(bundle)}, "Payload differs from staged artifact")
    producer = read(folder / "producer.json")
    expected = dict(source, schema=1, version=args.version, scopeSHA256=scope_hash,
                    qualificationSHA256=sha(folder / "qualification.json"), manifestSHA256=manifest_sha,
                    bundleIndexSHA256=sha(folder / "bundle-index.json"), legalInputs=legal_inputs(args.candidate))
    need(all(producer.get(k) == v for k, v in expected.items()), "Producer binding or license inputs changed")
    need(SHA.fullmatch(producer["controlPlaneSHA"]), "Producer control-plane identity missing")
    # Independently recheck OCI, exact source archive and recorded actual
    # upstream inspection using the candidate's existing tools. No downloads.
    env = dict(os.environ, VERSION=args.version, BUNDLE=str(bundle))
    subprocess.run(["bash", str(args.candidate / ".github/ci/release-bundle.sh"), "check"],
                   cwd=args.candidate, env=env, check=True, stdout=subprocess.DEVNULL)
    acceptance, security, docs = (read(folder / name) for name in ("acceptance.json", "security.json", "documentation.json"))
    packet_checks(acceptance, security, docs, scope, source, manifest, manifest_sha)
    chart = bundle / ("iacstack-controller-" + args.version[1:] + ".tgz")
    check_acceptance_receipts(folder, acceptance, manifest, manifest_sha, source,
                              crd_inventory(args.candidate, source["candidateSHA"], scope["previousVersion"], chart))
    validate_security_reports(folder, security, manifest)
    evidence_file(folder, docs["reportSHA256"])
    # Whitelist sanitized metadata only. Private paths, case logs, cloud
    # identifiers, full file inventory and scanner reports stay on private disk.
    native = {}
    if is_native(args.version):
        native["nativeAcceptance"] = verify_native_acceptance(folder, manifest, source)
    if args.version == "v0.9.0":
        if args.phase == "packet":
            need(producer["controlPlaneSHA"] == os.environ["GITHUB_SHA"], "Packet control changed since stage")
            native["packetRunID"] = int(os.environ["GITHUB_RUN_ID"])
        else:
            native["packetRunID"] = read(folder / "review-packet.json")["packetRunID"]
        native["chartArchiveSHA256"] = sha(chart)
        need(native["chartArchiveSHA256"] == manifest["chart_archive_sha256"], "Chart archive differs")
        native["kubectlInventorySHA256"] = sha(args.candidate / "licensing/native/kubectl.json")
    return dict(source, **native, schema=1, version=args.version, manifestSHA256=manifest_sha,
                bundleIndexSHA256=expected["bundleIndexSHA256"], scopeSHA256=scope_hash,
                producerSHA256=sha(folder / "producer.json"), qualificationSHA256=expected["qualificationSHA256"],
                acceptanceSHA256=sha(folder / "acceptance.json"), securitySHA256=sha(folder / "security.json"),
                documentationSHA256=sha(folder / "documentation.json"), legalInputsSHA256=digest(encode(expected["legalInputs"])),
                cliAssets=plugin_receipts(folder, scope, acceptance),
                digests=manifest["digests"], sourceArchiveSHA256=manifest["source_archive_sha256"],
                sourceOCIDigest=manifest["source_oci_digest"], sourceIndexSHA256=manifest["upstream_sources"]["source_index_sha256"],
                upstreamVerificationSHA256=manifest["upstream_sources"]["sha256"])


def integrated_product(root, approval, approved_main, api=gh):
    candidate = approval["candidateSHA"]
    if approval.get("version") == "v0.9.0":
        # Promotion and Latest must use the same reviewed main.
        need(api("git/ref/heads/main")["object"]["sha"] == approved_main, "Trusted main moved")
    if api("compare/" + candidate + "..." + approved_main)["status"] in ("ahead", "identical"):
        return
    # Linear protected history cannot retain a non-fast-forward PR head.
    # Require the exact integration selected in the trusted G2 record.
    record = approval.get("squashIntegration")
    need(isinstance(record, dict) and SHA.fullmatch(record["sha"]), "Missing reviewed squash identity")
    pr = api("pulls/" + run_id(record["pr"]))
    commit = record["sha"]
    need(pr["merged"] and pr["merge_commit_sha"] == commit and pr["base"]["ref"] == "main"
         and pr["head"]["sha"] == candidate
         and all(pr[k]["repo"]["full_name"] == REPO for k in ("head", "base")),
         "Frozen product was not integrated by the reviewed PR")
    subprocess.run(["git", "merge-base", "--is-ancestor", commit, approved_main], cwd=root, check=True)
    parents = git(root, "show", "-s", "--format=%P", commit).split()
    need(len(parents) == 1 and git(root, "rev-parse", candidate + "^{tree}") == approval["candidateTree"],
         "Unexpected squash parents or frozen source tree")
    need(git(root, "merge-tree", "--write-tree", parents[0], candidate)
         == git(root, "rev-parse", commit + "^{tree}"), "Squash differs from exact clean merge")
    # No product, dependency, chart, example or executable may have changed,
    # either before integration or in the commits between integration and G2.
    control = {".github/ci/release-gate.py", ".github/ci/scope.py",
               ".github/ci/reviewed-release.py", ".github/workflows/promote-reviewed.yml",
               "tests/release/test_reviewed_release.py",
               ".github/workflows/release-process-validation.yml", "tests/release/test_release_gate.py",
               "AGENTS.md", "RELEASE_PROCESS.md", "docs/release-normal.md",
               "licensing/release-scopes/" + approval["version"] + ".json",
               "licensing/artifact-reviews/" + approval["version"] + "-" + approval["packetSHA256"] + ".json"}
    for revision in (commit, approved_main):
        diff = git(root, "diff", "--no-renames", "--name-only", "-z", candidate, revision)
        for path in filter(None, diff.split("\0")):
            need(path in control or path == "README.md" or
                 (path.startswith(("docs/", "website/content/docs/")) and path.endswith(".md")),
                 "Integrated product differs from approved source: " + path)


def promotion_receipt(manifest, approval, approved_main, source_proof):
    return dict(manifest, publication_profile="generic-private-g2", main_sha=approved_main,
                accepted_manifest_sha256=approval["manifestSHA256"], packet_sha256=approval["packetSHA256"],
                review_sha256=approval["reviewSHA256"], corresponding_source=source_proof,
                cliAssets=approval["cliAssets"])


def promote(args, approval, approved_main):
    need(os.environ.get("GITHUB_WORKFLOW_REF") == REPO + "/.github/workflows/release.yml@refs/heads/main"
         and os.environ.get("GITHUB_JOB") == "promote", "Publish through the protected Controller release job")
    need(git(CONTROL, "rev-parse", "HEAD") == approved_main,
         "Promotion requires the exact current trusted main control checkout")
    integrated_product(CONTROL, approval, approved_main)
    if args.version == "v0.9.0":
        # The candidate checkout includes main history (fetch-depth 0).
        allowed = {"licensing/release-scopes/v0.9.0.json",
                   "licensing/artifact-reviews/v0.9.0-" + approval["packetSHA256"] + ".json"}
        changed = git(args.candidate, "diff", "--name-only", "-z", "--no-renames",
                      approval["candidateSHA"], approved_main).strip("\0")
        need(set(changed.split("\0")) == allowed, "Main differs outside exact G1/G2 records")
    manifest, source_proof = transfer_verified(args, approval["candidateSHA"],
                                               approval["manifestSHA256"], approval["bundleIndexSHA256"])
    receipt = promotion_receipt(manifest, approval, approved_main, source_proof)
    out = args.private / "promotion.json"
    if out.exists():
        need(read(out) == receipt, "Existing promotion receipt differs")
    else:
        write(out, receipt)
    print("PASS: promoted exact accepted digests; anonymous source and manifest reads verified. No GitHub release/tag created.")


def check_frozen_index(folder, index_sha):
    path = folder / "bundle-index.json"
    need(sha(path) == index_sha and read(path) == {"schema": 1, "files": inventory(folder / "bundle")},
         "Frozen bundle changed before publication")


def transfer_verified(args, candidate_sha, manifest_sha, index_sha):
    """Publish only the caller-verified bundle. Never overwrite registry tags."""
    # The first public write is the source, before any image or chart.
    if args.version == "v0.9.0":
        check_frozen_index(args.private, index_sha)
    # Verify existing Git tag identity (if any) before copying anything.
    # A different tag is never overwritten.
    existing = subprocess.run(["git", "ls-remote", "--tags", "https://github.com/" + REPO,
                               "refs/tags/" + args.version, "refs/tags/" + args.version + "^{}"],
                              capture_output=True, text=True, check=True)
    refs = dict((ref, value) for value, ref in (line.split() for line in existing.stdout.splitlines()))
    if refs:
        tag = "refs/tags/" + args.version
        need(refs.get(tag + "^{}", refs.get(tag)) == candidate_sha, "Existing Git tag differs")
    token, actor = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_ACTOR")
    need(token and actor, "Explicit authorized registry credentials required")
    bundle = args.private / "bundle"
    manifest_path = bundle / "manifest.json"
    manifest = read(manifest_path)
    need(sha(manifest_path) == manifest_sha and manifest["source_sha"] == candidate_sha
         and manifest["version"] == args.version, "Approved manifest changed")
    spec = importlib.util.spec_from_file_location("release_source", args.candidate / ".github/ci/release-source.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    helper.check(bundle, manifest_path)
    targets = {t: ("ghcr.io/iacstack/charts/iacstack-controller:" + args.version[1:] if t == "chart"
                   else "ghcr.io/iacstack/iacstack-" + t + ":" + args.version) for t in sorted(targets_for(args.version))}
    with tempfile.TemporaryDirectory(prefix="release-auth-", dir=args.private) as temporary:
        config = Path(temporary) / "registry.json"
        config.write_text('{"auths":{}}')
        config.chmod(0o600)
        env = dict(os.environ, ORAS_REGISTRY_CONFIG=str(config), DOCKER_CONFIG=temporary)
        subprocess.run(["oras", "login", "--registry-config", str(config), "ghcr.io", "--username", actor,
                        "--password-stdin"], input=token.encode(), env=env, capture_output=True, check=True)
        skip = set()
        for target, ref in targets.items():
            actual = subprocess.run(["oras", "manifest", "fetch", "--registry-config", str(config),
                                     "--descriptor", ref], env=env, capture_output=True, text=True)
            if actual.returncode == 0:
                need(json.loads(actual.stdout)["digest"] == manifest["digests"][target],
                     "Existing registry tag differs")
                skip.add(target)
            else:
                need(re.search(r"MANIFEST_UNKNOWN|NAME_UNKNOWN|404\s*Not\s*Found|manifest unknown|name unknown|: not found",
                               actual.stderr, re.I), "Cannot verify registry destination state")
        # Both callers authorize source before binaries.
        # Publish source only, then prove actual anonymous access before
        # allowing any non-source copy. The legacy fixed-version gate is
        # neither invoked nor relaxed; this gate is independent.
        if args.version == "v0.9.0":
            check_frozen_index(args.private, index_sha)
        helper.copy_source(bundle, manifest, "iacstack", ["--registry-config", str(config)], env)
        source_proof = helper.verify(manifest_path, "iacstack")
        need(source_proof["sha256"] == manifest["source_archive_sha256"], "Source anonymous access proof differs")
        # Detect private transport drift again before public binary writes.
        need(read(args.private / "bundle-index.json") == {"schema": 1, "files": inventory(bundle)}
             and sha(args.private / "bundle-index.json") == index_sha, "Accepted bundle changed")
        for target, ref in targets.items():
            want = manifest["digests"][target]
            if target not in skip:
                subprocess.run(["oras", "cp", "--to-registry-config", str(config), "--from-oci-layout",
                                str(bundle / target) + "@" + want, ref], env=env, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            actual = json.loads(subprocess.check_output(["oras", "manifest", "fetch", "--registry-config", str(config),
                                                         "--descriptor", ref], env=env, stderr=subprocess.DEVNULL))
            need(actual["digest"] == want, "Published image/chart digest differs")
    # Anonymous manifest fetch only. Full anonymous consumer pull and
    # release draft / Latest are separate post-promotion acceptance tasks.
    with tempfile.TemporaryDirectory(prefix="release-anonymous-", dir=args.private) as temporary:
        config = Path(temporary) / "registry.json"
        config.write_text('{"auths":{}}')
        env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG")}
        env.update(ORAS_REGISTRY_CONFIG=str(config), DOCKER_CONFIG=temporary)
        for target, ref in targets.items():
            actual = json.loads(subprocess.check_output(["oras", "manifest", "fetch", "--registry-config", str(config),
                                                         "--descriptor", ref], env=env, stderr=subprocess.DEVNULL))
            need(actual["digest"] == manifest["digests"][target], "Anonymous registry digest differs")
    return manifest, source_proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("preflight", "collect-eks", "native-stage", "stage", "prepare-acceptance", "scan-controller", "packet", "authorize", "promote"))
    parser.add_argument("--version", required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--trivy-archive", type=Path, help="Local candidate-pinned scanner archive for scan-controller")
    args = parser.parse_args()
    private_dir(args.private)
    need(not args.private.is_relative_to(args.candidate.resolve()) and not args.private.is_relative_to(CONTROL),
         "Private stage must be outside both Git checkouts")
    need(VERSION.fullmatch(args.version), "Exact release version required")
    need(not git(args.candidate, "status", "--porcelain"), "Candidate checkout is dirty")
    need(not git(CONTROL, "status", "--porcelain"), "Release control checkout is dirty")
    source = source_id(args.candidate)
    scope, main_sha, scope_hash = trusted_main("licensing/release-scopes/" + args.version + ".json")
    scope_check(scope, args.version, source)
    subprocess.run([sys.executable, "-B", str(args.candidate / "scripts/check-license.py")],
                   cwd=args.candidate, check=True, stdout=subprocess.DEVNULL)
    if args.phase == "preflight":
        print("PASS: exact source, static legal inputs and approved G1 scope; no distribution authorization")
        return
    if args.phase == "collect-eks":
        materialize_eks(args, scope, source)
        return
    report = qualification(read(args.private / "qualification.json"), scope, source, args.candidate, folder=args.private)
    verify_reports(args.private, report, scope)
    if args.phase == "native-stage":
        native_stage(args, source, scope_hash)
    elif args.phase == "stage":
        stage(args, scope, source, scope_hash, report)
    elif args.phase == "prepare-acceptance":
        prepare_acceptance(args, source, scope_hash, scope)
    elif args.phase == "scan-controller":
        scan_controller(args, source, scope_hash)
    else:
        data = packet(args, scope, source, scope_hash)
        raw = encode(data)
        if args.phase == "packet":
            print(raw.decode(), end="")
        else:
            h = digest(raw)
            if args.version == "v0.9.0":
                need(os.environ.get("PACKET") == h == sha(args.private / "review-packet.json"),
                     "Selected packet is not the accepted private packet")
            review, approved_main, review_hash = trusted_main("licensing/artifact-reviews/" + args.version + "-" + h + ".json")
            review_check(review, h, data)
            if args.version == "v0.9.0":
                packet_producer(data["packetRunID"], read(args.private / "producer.json")["controlPlaneSHA"],
                                review["approvedAt"])
            need(gh("compare/" + read(args.private / "producer.json")["controlPlaneSHA"] + "..." + approved_main)["status"] in ("ahead", "identical"),
                 "Producer is not an ancestor of the trusted review")
            approval = dict(data, status="FULL_ARTIFACT_REVIEW_APPROVED", packetSHA256=h,
                            reviewMainSHA=approved_main, reviewSHA256=review_hash)
            if "squashIntegration" in review:
                approval["squashIntegration"] = review["squashIntegration"]
            if args.phase == "authorize":
                print(encode(approval).decode(), end="")
            else:
                promote(args, approval, approved_main)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("RELEASE BLOCKED: " + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__)) from None

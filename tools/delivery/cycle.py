#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only CI rehearsal and isolated local Kind adapter. Never dispatch a release."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

from package import DRIVERS, ROOT, TOOLS, compare, digest, encode, gate, need, read, recipe, rehearsal, sha

sys.path.insert(0, str(ROOT / "tests/e2e"))
import qualification as profiles
from parity.suite import inventory

BRANCH = "test/release-homologation"
ROUTER = runpy.run_path(str(ROOT / ".github/ci/scope.py"))


def catalog():
    groups = {}
    for driver in DRIVERS:
        for tool in TOOLS:
            cases = inventory(driver, [])
            if driver == "argo":
                cases.append("helm-uninstall")
            else:
                cases = ["setup", *cases, "cleanup"]
            groups[driver + "/" + tool] = cases
    for profile in profiles.PROFILES:
        if not profile.startswith("tekton-"):
            groups["supplement/" + profile] = sorted(profiles.required(profile))
    return groups


def ids(groups):
    return [group + "/" + case for group, cases in groups.items() for case in cases]


def select(requested):
    groups = catalog()
    need(set(requested) <= set(ids(groups)), "Unknown case")
    if not requested:
        return groups
    result = {}
    for group, cases in groups.items():
        chosen = [case for case in cases if group + "/" + case in requested]
        if not chosen:
            continue
        if group.startswith("supplement/") or set(chosen) <= {"setup", "cleanup"}:
            result[group] = cases
            continue
        if "helm-uninstall" in chosen and "quickstart" not in chosen:
            chosen.append("quickstart")
        if "quickstart" in chosen:
            chosen.append("helm-uninstall")
        if group.startswith("tekton/"):
            chosen = [case for case in chosen if case not in {"setup", "cleanup"}]
            chosen = ["setup", *inventory("tekton", profiles.selection(
                "tekton-" + group.split("/")[1], " ".join(chosen))), "cleanup"]
        result[group] = [item for item in cases if item in chosen]
    return result


def command(group, cases, dest):
    engine, tool = group.split("/")
    py = [sys.executable, "-Bu"]
    if engine == "supplement":
        return py + ["tests/e2e/qualification.py", tool]
    if engine == "tekton":
        if cases == catalog()[group]:
            return py + ["tests/e2e/qualification.py", "tekton-" + tool]
        selected = [c for c in cases if c not in {"setup", "cleanup", "helm-uninstall"}]
        return py + ["tests/e2e/qualification.py", "tekton-" + tool, "--tekton-cases", " ".join(selected)]
    return py + ["tests/e2e/parity/suite.py", "regression", "--execution-engine", engine,
                 "--engine", tool, "--output", str(dest)] + [
        v for case in cases if case != "helm-uninstall" for v in ("--scenario", case)]


def dev(paths):
    scope = ROUTER["required_pr_checks"](ROUTER["classify"](paths), "dev/local", "main")
    checks = [name for name, selected in scope.items() if selected]
    return dict(checks=checks, profile=ROUTER["kind_profile"](paths) if scope["smoke"] else None,
                qualification=False)


def snapshot(version, previous, mode, inputs, eks):
    need(not gate["git"](ROOT, "status", "--porcelain", "--untracked-files=normal"),
         "Clean checkout required")
    plan = recipe(version, previous, mode)
    if mode == "release":
        need(gate["git"](ROOT, "branch", "--show-current") == BRANCH, "Use the sole homologation branch")
    need(inputs.stat().st_size > 0 and not inputs.resolve().is_relative_to(ROOT), "External inputs required")
    return dict(gate["source_id"](ROOT), branch=BRANCH, inputsSHA256=sha(inputs),
                harnessSHA=gate["git"](ROOT, "rev-parse", "HEAD"),
                catalogSHA256=digest(encode(catalog())), plan=plan, eksRequested=eks)


def private(slot):
    need(slot.resolve() == slot.absolute() and not slot.resolve().is_relative_to(ROOT)
         and slot.is_dir() and slot.stat().st_uid == os.getuid()
         and slot.stat().st_mode & 0o077 == 0, "Use a private external directory")


def freeze(slot, record):
    slot.mkdir(mode=0o700, exist_ok=True)
    private(slot)
    gate["write"](slot / "candidate.json", record)


def binding(slot, inputs):
    private(slot)
    frozen = read(slot / "candidate.json")
    plan = frozen["plan"]
    need(frozen == snapshot(plan["version"], plan["previous"], plan["mode"],
                            inputs, frozen["eksRequested"]), "Candidate, catalog or inputs changed")
    return frozen


def status(group, cases, log, code, clean):
    passed, failed = set(), set()
    driver, tool = group.split("/")
    with log.open(errors="replace") as stream:
        for line in stream:
            line = line.rstrip()
            if driver == "argo":
                if line.startswith("PASS "):
                    passed.add(line[5:])
                elif line.startswith("FAIL "):
                    failed.add(line[5:].split(":")[0])
            elif profiles.MARKER.fullmatch(line):
                profile = tool if driver == "supplement" else "tekton-" + tool
                engine, binary, _ = profiles.plan(profile, log.parent)
                if profile == "argo-contracts":
                    # qualification.py has already normalized the driver's plain markers.
                    item = line if line in {
                        profiles.marker(prefix + name + suffix, profile, engine, binary)
                        for name in profiles.ARGO for prefix, suffix in (("PASS ", ""), ("FAIL ", ":"))
                    } else None
                else:
                    item = profiles.marker(line, profile, engine, binary)
                if item and item.startswith(("PASS ", "FAIL ")):
                    (passed if item.startswith("PASS ") else failed).add(profiles.evidence_key(profile, item))
    # A failed group cannot contribute isolated passes without stronger job evidence.
    if not clean:
        return "BLOCKED"
    return "PASS" if code == 0 and not failed and passed == set(cases) else "FAIL"


def history(slot, frozen, namespace):
    states = dict.fromkeys(ids(catalog()), "NOT_RUN")
    previous = digest(encode(frozen))
    base = slot / namespace
    need(not base.is_symlink(), "Linked history")
    attempts = sorted(base.iterdir()) if base.exists() else []
    for number, folder in enumerate(attempts, 1):
        need(folder.name == f"{number:06d}" and not folder.is_symlink(), "Attempt gap or alias")
        record = read(folder / "receipt.json")
        group, cases = record["group"], record["cases"]
        need(record["previous"] == previous and record["namespace"] == namespace
             and record["attempt"] == number and cases and
             select([group + "/" + c for c in cases]) == {group: cases}, "Invalid attempt chain")
        log = folder / "output.log"
        need(sha(log) == record["logSHA256"], "Evidence bytes changed")
        result = status(group, cases, log, record["exitCode"], record["clean"] is True)
        states.update({group + "/" + case: result for case in cases})
        previous = sha(folder / "receipt.json")
    return states, previous, len(attempts)


def schedule(states, requested, retry):
    if retry == "failed":
        need(not requested, "Do not filter failed groups")
        requested = [key for key, value in states.items() if value == "FAIL"]
        return select(requested) if requested else {}
    if retry == "affected":
        need(requested, "Specify affected case IDs")
    return select(requested)


def empty():
    return not subprocess.check_output(["kind", "get", "clusters"], text=True).strip()


@contextmanager
def lease(slot):
    private(slot)
    with (slot / "candidate.json").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def queues():
    # Planning data only. Never enqueue from this process.
    return {
        "diagnostic": {"group": "delivery-diagnostic-${{ github.run_id }}-${{ github.run_attempt }}",
                       "cancel-in-progress": False},
        "homologation": {"group": "delivery-homologation", "cancel-in-progress": False, "queue": "max"},
        "publication": {"group": "publish-release", "cancel-in-progress": False, "queue": "max"},
    }


def run_group(group, cases, folder):
    log = folder / "output.log"
    with log.open("xb") as stream:
        proc = subprocess.run(command(group, cases, folder), cwd=ROOT,
                              env=dict(os.environ, RUNNER_TEMP=str(folder)),
                              stdout=stream, stderr=subprocess.STDOUT)
    clean = empty()
    return log, proc.returncode, clean


def execute(slot, inputs, frozen, namespace, groups):
    need(not os.environ.get("CI") and __debug__ and not os.environ.get("PYTHONOPTIMIZE"),
         "Local isolated execution only")
    need(not any(k.startswith(("AWS_", "GH_TOKEN", "GITHUB_TOKEN")) for k in os.environ),
         "Use a credential-free lab")
    for group, cases in groups.items():
        need(binding(slot, inputs) == frozen and empty(), "Candidate drift or occupied Kind host")
        states, previous, count = history(slot, frozen, namespace)
        need("BLOCKED" not in states.values(), "Inspect failed cleanup before retry")
        folder = slot / namespace / f"{count + 1:06d}"
        folder.mkdir(mode=0o700, parents=True)
        log, code, clean = run_group(group, cases, folder)
        need(binding(slot, inputs) == frozen, "Candidate changed during execution")
        gate["write"](folder / "receipt.json", dict(previous=previous, namespace=namespace,
                      group=group, cases=cases, attempt=count + 1, logSHA256=sha(log),
                      exitCode=code, clean=clean))
        need(clean, "Cleanup incomplete")
    return history(slot, frozen, namespace)[0]


def coverage(states, frozen):
    need(set(states) == set(ids(catalog())), "Coverage universe mismatch")
    complete = all(value == "PASS" for value in states.values())
    return dict(kind="COMPLETE" if complete else "INCOMPLETE", cases=states,
                eks="NOT_RUN", pendingCloud=frozen["eksRequested"], publication="DISABLED",
                evidence="local-only")


def result(states, frozen):
    required = set(ids(catalog()))
    missing = sorted(required - set(states))
    unexpected = sorted(set(states) - required)
    failed = sorted(k for k in required & set(states) if states[k] != "PASS")
    complete = not (missing or failed or unexpected)
    return dict(kind="PASS" if complete else "FAIL", required=len(required),
                passed=len(required) - len(missing) - len(failed), missing=missing,
                failed=failed, unexpected=unexpected, eks="NOT_RUN", publication="DISABLED",
                evidence="local-only", verdict="PASS" if complete and not frozen["eksRequested"] else "FAIL")


def emit(data):
    print(json.dumps(data, sort_keys=True), flush=True)
    if data["verdict"] != "PASS":
        raise SystemExit(1)


def request(frozen, states, chain):
    """A reproducible dry-run request. No caller-supplied green status or executable callback."""
    plan = frozen["plan"]
    if plan["mode"] == "release":
        need(coverage(states, frozen)["kind"] == "COMPLETE" and not frozen["eksRequested"],
             "Incomplete coverage or outstanding cloud session")
    jobs = []
    for item in plan["build"]:
        jobs.append(["docker", "buildx", "build", "--platform", item["platform"],
                     "--target", item["target"], "--label", "org.opencontainers.image.version=" + plan["version"],
                     "--label", "org.opencontainers.image.revision=" + frozen["candidateSHA"],
                     "--provenance=mode=min", "--sbom=true", "--output",
                     "type=oci,tar=false,dest=native/" + item["platform"].split("/")[1] + "/" + item["target"], "."])
    return dict(schema=1, frozen=digest(encode(frozen)), evidence=chain, plan=plan,
                native=jobs, checkout=frozen["candidateSHA"], tree=frozen["candidateTree"],
                chart=["helm", "package", "charts/iacstack-controller", "--version", plan["chart"]["version"],
                       "--app-version", plan["version"], "--destination", "bundle"],
                cli=dict(adapter=".github/ci/release-cli.py", function="package", platforms=plan["clients"]),
                requires=["verified-G1", "trusted-producers", "retained-private-stage", "source-correspondence"],
                execution="DISABLED")


def reserve(slot, frozen, states, chain):
    record = request(frozen, states, chain)
    path = slot / "request.json"
    if path.exists():
        need(read(path) == record, "New inputs require a new reviewed slot")
    else:
        gate["write"](path, record)
    return dict(requestSHA256=sha(path), execution="DISABLED")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check")
    commands.add_parser("preview-result")
    commands.add_parser("dev").add_argument("paths", nargs="+")
    for action in ("plan", "freeze", "schedule", "run-kind", "coverage", "result", "build-plan", "inspect", "recheck"):
        sub = commands.add_parser(action)
        if action in ("plan", "freeze"):
            sub.add_argument("--version", required=True)
            sub.add_argument("--previous", required=True)
            sub.add_argument("--mode", choices=("diagnostic", "release"), default="diagnostic")
            sub.add_argument("--eks", action="store_true", help="Plan only, never connects to AWS")
        if action != "plan":
            sub.add_argument("--slot", type=Path, required=True)
            sub.add_argument("--inputs", type=Path, required=True)
        if action in ("schedule", "run-kind"):
            sub.add_argument("--case", action="append", default=[])
            sub.add_argument("--retry", choices=("failed", "affected"))
        if action in ("inspect", "recheck"):
            sub.add_argument("--stage", type=Path, required=True)
        if action == "recheck":
            sub.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.action == "preview-result":
        # CI step outcome is only about the offline rehearsal. It is never an input to qualification.
        return emit(dict(verdict="PASS" if os.getenv("REHEARSAL_OUTCOME") == "success" else "FAIL",
                         evidence="fixture-checks-only", kind="NOT_RUN", eks="NOT_RUN", publication="DISABLED"))
    if args.action == "check":
        need(__debug__, "Enable Python assertions")
        for folder, pattern in (("tools/delivery", "test_cycle.py"), ("tests/e2e", "test_native_kind.py"),
                                ("tests/e2e", "test_qualification.py"), ("tests/release", "test_release_gate.py")):
            need((ROOT / folder / pattern).is_file(), "Missing suite")
            subprocess.run([sys.executable, "-B", "-m", "unittest", "discover",
                            "-s", folder, "-p", pattern], check=True)
        return
    if args.action == "dev":
        return dev(args.paths)
    if args.action == "plan":
        return dict(gate["source_id"](ROOT), branch=BRANCH, kind=catalog(), concurrency=queues(),
                    eks=dict(status="NOT_RUN", phases=["preflight", "up", "test", "down", "absence"]
                             if args.eks else []), package=recipe(args.version, args.previous, args.mode))
    slot = args.slot.absolute()
    if args.action == "freeze":
        record = snapshot(args.version, args.previous, args.mode, args.inputs, args.eks)
        freeze(slot, record)
        return dict(frozen=digest(encode(record)), publication="DISABLED")
    with lease(slot):
        return operate(args, slot)


def operate(args, slot):
    frozen = binding(slot, args.inputs)
    states, chain, _ = history(slot, frozen, "regression")
    if args.action == "result":
        return emit(result(states, frozen))
    if args.action == "coverage":
        return coverage(states, frozen)
    if args.action == "build-plan":
        return reserve(slot, frozen, states, chain)
    if args.action in ("inspect", "recheck"):
        need(read(slot / "request.json") == request(frozen, states, chain), "Build inputs changed")
        need(coverage(states, frozen)["kind"] == "COMPLETE" and not frozen["eksRequested"]
             and frozen["plan"]["mode"] == "release", "Unqualified or diagnostic scope")
        private(args.stage)
        record = compare(args.stage, gate["source_id"](ROOT), frozen["plan"])
        record.update(candidate=digest(encode(frozen)), history=chain)
        seal = slot / "payload.json"
        if args.action == "inspect":
            gate["write"](seal, record)
            return dict(payloadSHA256=digest(encode(record)), publication="DISABLED")
        private(args.reports)
        paths = list(args.reports.iterdir())
        reports = {p.stem.replace("__", "/"): p for p in paths}
        need(len(reports) == len(paths), "Duplicate reports")
        need(all(p.name == case.replace("/", "__") + ".json" for case, p in reports.items()),
             "Unexpected report name")
        return dict(reportsSHA256=rehearsal(frozen["plan"], read(seal), record, reports),
                    publication="DISABLED")
    namespace = "diagnostic" if args.case and not args.retry else "regression"
    groups = schedule(states, args.case, args.retry)
    if args.action == "schedule":
        return dict(namespace=namespace, groups=groups, executed=False)
    need(not (slot / "request.json").exists(), "Build request already frozen")
    need(groups, "No eligible cases to execute")
    observed = execute(slot, args.inputs, frozen, namespace, groups)
    if namespace == "regression":
        return emit(result(observed, frozen))
    return emit(dict(namespace=namespace, selected=ids(groups), kind="NOT_RUN", eks="NOT_RUN",
                     publication="DISABLED", verdict="PASS" if all(
                         observed[key] == "PASS" for key in ids(groups)) else "FAIL"))


if __name__ == "__main__":
    try:
        output = main()
        if output is not None:
            print(json.dumps(output, sort_keys=True, indent=2))
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as error:
        if sys.argv[1:2] in (["result"], ["run-kind"]):
            emit(dict(verdict="FAIL", kind="FAIL", eks="NOT_RUN", publication="DISABLED",
                      reason="invalid-or-unavailable-evidence"))
        raise SystemExit(f"Delivery preview blocked ({type(error).__name__})") from None

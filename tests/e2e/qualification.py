"""Run one supplemental Kind profile, retaining raw output only on the disposable runner."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from parity.suite import inventory


ROOT = Path(__file__).resolve().parents[2]
ARGO = ("managed-approval", "s3-state", "html-report")
ADOPTION = {"bootstrap", "review", "approve", "readonly", "event", "reject", "cleanup"}
TYPED = {"argo": ("terraform", "Workflow"), "tekton": ("tofu", "TaskRun")}
TYPED_CASES = {"typed-values", "typed-empty", "typed-omitted", "typed-wrong-type", "typed-event"}
PROFILES = ("continuous", "adoption-pvc", "typed-inputs", "argo-contracts", "tekton-terraform", "tekton-tofu")
MARKER = re.compile(
    r"(START|ASSERT|PASS|FAIL) case=([a-z0-9-]{1,64}) engine=(argo|tekton|mixed) binary=(terraform|tofu|both)"
    r" child=(none|CustomRun|TaskRun|Workflow|PipelineRun) check=([a-z0-9_-]{1,64})"
)


def selection(profile, raw):
    if not raw:
        return []
    requested = set(raw.split())
    all_cases = inventory("tekton", [])
    if profile not in ("tekton-terraform", "tekton-tofu") or not requested or not requested <= set(all_cases):
        raise ValueError("Choose valid Tekton scenarios for a targeted Tekton dispatch")
    # Preserve canonical order, include dependency checks and let suite.py
    # append the uninstall assertion at the end of any quickstart run.
    if "helm-uninstall" in requested:
        requested.add("quickstart")
    return [case for case in all_cases if case in requested and case != "helm-uninstall"]


def plan(profile, dest, selected=()):
    if profile == "typed-inputs":
        return "mixed", "both", ["bash", "tests/e2e/adoption/typed/qualify.sh"]
    if profile == "continuous":
        return "argo", "terraform", [sys.executable, "-Bu", "tests/e2e/continuous.py", str(dest)]
    if profile == "adoption-pvc":
        return "argo", "tofu", ["bash", "tests/e2e/adoption/qualify.sh"]
    if profile == "argo-contracts":
        cmd = [sys.executable, "-Bu", "tests/e2e/run.py", "--engine", "terraform",
               "--timeout", "420", "--diagnostics", str(dest)]
        for case in ARGO:
            cmd.extend(["--scenario", case])
        return "argo", "terraform", cmd
    if profile not in PROFILES:
        raise ValueError("Unknown profile")
    tool = profile.removeprefix("tekton-")
    return "tekton", tool, [sys.executable, "-Bu", "tests/e2e/parity/suite.py", "regression",
                            "--execution-engine", "tekton", "--engine", tool, "--output", str(dest),
                            *(arg for case in selected for arg in ("--scenario", case))]


def marker(line, profile, engine, binary):
    # No raw commands, UIDs, manifests, Terraform output or exception text in public CI.
    if profile == "argo-contracts":
        for case in ARGO:
            if line == "PASS " + case:
                return f"PASS case={case} engine=argo binary=terraform child=Workflow check=completed"
            if line.startswith("FAIL " + case + ":"):
                return f"FAIL case={case} engine=argo binary=terraform child=Workflow check=scenario"
        return None
    match = MARKER.fullmatch(line)
    if match and profile == "typed-inputs":
        outcome, case, driver, tool, child, check = match.groups()
        if driver == "mixed":
            if (tool, child) != ("both", "none") or case not in {"setup", "cleanup"}:
                return None
            target = "both_ready" if case == "setup" else "lab_removed"
        elif TYPED.get(driver) == (tool, child) and case in TYPED_CASES | {"typed-setup"}:
            target = "plan" if case in TYPED_CASES else None
        else:
            return None
        if outcome == "PASS" and check == target:
            return line
        if outcome == "FAIL" and (check == "lab_removed" or re.fullmatch(r"line_[0-9]+", check)):
            return line
        return None
    if match and match.group(3, 4) == (engine, binary):
        return line
    return None


def evidence_key(profile, line):
    _, case, driver, *_ = MARKER.fullmatch(line).groups()
    if profile == "typed-inputs" and driver != "mixed":
        return driver + "/" + case
    return case


def required(profile, selected=()):
    if profile == "typed-inputs":
        return {"setup", "cleanup"} | {engine + "/" + case for engine in TYPED for case in TYPED_CASES}
    if profile == "argo-contracts":
        return set(ARGO)
    if profile == "adoption-pvc":
        return ADOPTION.copy()
    if profile == "continuous":
        return {"setup", "admission", "before-claim", "exclusive", "partial", "recovery", "direct-drift", "cleanup"}
    return set(inventory("tekton", selected)) | {"setup", "cleanup"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("--tekton-cases", default="")
    args = parser.parse_args()
    profile = args.profile
    try:
        selected = selection(profile, args.tekton_cases)
    except ValueError as error:
        parser.error(str(error))
    os.chdir(ROOT)
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):
        raise SystemExit("Keep assertions enabled")
    if subprocess.check_output(["kind", "get", "clusters"], text=True).strip():
        raise SystemExit("Use an empty isolated Kind runner")
    passed = set()
    failed = False
    with tempfile.TemporaryDirectory(prefix="qualification-", dir=os.environ["RUNNER_TEMP"]) as directory:
        dest = Path(directory)
        engine, binary, cmd = plan(profile, dest, selected)
        if selected:
            print("Targeted retest only. Required cases", ",".join(sorted(required(profile, selected))), flush=True)
        print(f"Profile {profile} on {engine} with {binary}", flush=True)
        with (dest / "private.log").open("wb") as log:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
                for raw in proc.stdout:
                    log.write(raw)
                    item = marker(raw.decode("utf8", errors="replace").rstrip(), profile, engine, binary)
                    if item:
                        print(item, flush=True)
                        if item.startswith("PASS "):
                            passed.add(evidence_key(profile, item))
                        elif item.startswith("FAIL "):
                            failed = True
                code = proc.wait()
        if subprocess.check_output(["kind", "get", "clusters"], text=True).strip():
            raise SystemExit("Kind cleanup incomplete")
        if code or failed:
            raise SystemExit(f"Failed {profile} with exit {code}. Review the last bounded assertion.")
        missing = required(profile, selected) - passed
        if missing:
            raise SystemExit("Missing scenario evidence: " + ",".join(sorted(missing)))
        scope = "targeted retest" if selected else "complete profile"
        print(f"{profile} {scope} verified with empty final Kind inventory", flush=True)


if __name__ == "__main__":
    main()

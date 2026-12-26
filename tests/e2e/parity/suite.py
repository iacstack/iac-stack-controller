#!/usr/bin/env python3
"""Common inventory and public entry point for native Kind regression and matched benchmarks."""

import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from parity.evidence import report  # noqa: E402
from run import SCENARIOS  # noqa: E402  (the driver is executable from any directory)


EXTRA = (
    "baseline",
    "retry",
    "deny",
    "decline",
    "expire",
    "cancel",
    "tamper",
    "capture",
    "capture-infra",
    "impact",
    "window",
    "scale",
)


def inventory(engine, selected):
    cases = list(dict.fromkeys(selected or SCENARIOS))
    if engine == "tekton":
        if not selected:
            cases.extend(EXTRA)
        if "window" in cases and "impact" not in cases:
            cases.insert(cases.index("window"), "impact")
        if "quickstart" in cases:
            cases.append("helm-uninstall")
    return cases


def tekton_regression(target, env, binary, cases):
    # Only bounded case markers may reach the public console. The lab inherits
    # a separate FD, never passed through to kubectl, runners or Docker.
    env = env | {"PARITY_BINARY": binary, "PARITY_COMPOSE": "governed" if "governed" in cases else ""}
    env.pop("PARITY_REPORT_FD", None)
    with (target / "private.log").open("xb") as log:
        log.write(("Candidate " + env["CANDIDATE"] + "\n").encode("ascii"))
        log.flush()

        def phase(case, check, action):
            report("START", case, binary, check)
            try:
                subprocess.run(["bash", HERE / "kind.sh", action], check=True, env=env,
                               stdout=log, stderr=subprocess.STDOUT)
            except (OSError, subprocess.CalledProcessError):
                report("FAIL", case, binary, check)
                raise SystemExit(1) from None
            report("PASS", case, binary, check)

        try:
            phase("setup", "isolated_kind", "tekton")
            with os.fdopen(os.dup(sys.stdout.fileno()), "wb") as channel:
                fd = channel.fileno()
                p = subprocess.run(
                    [sys.executable, "-Bu", HERE / "lab.py", "--engine", binary, *cases],
                    env=env | {"PARITY_REPORT_FD": str(fd)}, pass_fds=(fd,),
                    stdout=log, stderr=subprocess.STDOUT,
                )
                if p.returncode:
                    raise SystemExit(1)
        finally:
            if (target / "created").exists():
                phase("cleanup", "lab_removed", "down")
            else:
                report("FAIL", "cleanup", binary, "ownership_unconfirmed")
                raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["regression", "benchmark", "inventory"])
    parser.add_argument("--execution-engine", choices=["argo", "tekton"], required=True)
    parser.add_argument("--engine", choices=["terraform", "tofu"])
    parser.add_argument("--scenario", action="append", choices=list(SCENARIOS) + list(EXTRA))
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--in-flight", type=int, default=5)
    parser.add_argument("--waiting", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path(tempfile.gettempdir()) / "iacstack-kind")
    args = parser.parse_args()
    engine = args.execution_engine
    cases = inventory(engine, args.scenario)
    if engine == "argo" and any(c in EXTRA for c in cases):
        parser.error("Tekton-only extension. Use the separate RFC mixed profile for Argo probes.")
    if args.operation == "inventory":
        print(json.dumps(cases))
        return
    if args.operation == "benchmark":
        if args.scenario or args.engine:
            parser.error("Use both binaries without scenario filters in a benchmark.")
        if args.count % 2 or not (
            2 <= args.count <= 100 and 2 <= args.waiting <= 30 and 1 <= args.in_flight <= 8
        ):
            parser.error("Use an even count 2..100, waiting 2..30, in-flight 1..8")
    elif not args.engine:
        parser.error("--engine required for regression")
    if not __debug__ or os.getenv("PYTHONOPTIMIZE"):
        parser.error("Tests require enabled assertions")
    os.chdir(ROOT)
    candidate = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"]):
        parser.error("Qualification requires a clean candidate checkout")
    label = "iacstack-rfc005-007-" + engine + "-" + secrets.token_hex(4)
    target = args.output.resolve() / label
    target.mkdir(mode=0o700, parents=True)
    env = os.environ | dict(
        D=str(target),
        LAB=label,
        KUBECONFIG=str(target / "kubeconfig"),
        CANDIDATE=candidate,
        PATH=str(target) + os.pathsep + os.environ["PATH"],
        IACSTACK_KIND_FAST_REQUEUE="1",
    )
    if args.operation == "regression" and engine == "tekton":
        return tekton_regression(target, env, args.engine, cases)
    print("Kind lab", target, "candidate", candidate, flush=True)

    def execute(*cmd):
        subprocess.run(cmd, check=True, env=env)

    if args.operation == "regression" and engine == "argo":
        execute(
            sys.executable,
            "-Bu",
            HERE.parent / "run.py",
            "--cluster-prefix",
            "iacstack-rfc005-007-argo",
            "--diagnostics",
            target,
            "--timeout",
            "360",
            "--engine",
            args.engine,
            *(arg for case in cases for arg in ("--scenario", case)),
        )
        return
    try:
        execute("bash", HERE / "kind.sh", engine)
        if args.operation == "benchmark":
            execute(
                sys.executable,
                "-Bu",
                HERE / "benchmark.py",
                "--execution-engine",
                engine,
                "--count",
                str(args.count),
                "--in-flight",
                str(args.in_flight),
                "--waiting",
                str(args.waiting),
                "setup",
                "functional",
                "idle",
                "performance",
                "waiting",
                "resilience",
                "operations",
            )
            execute(sys.executable, "-Bu", HERE / "drain.py")
            execute(sys.executable, "-B", HERE / "summarize.py", target / "benchmark")
    finally:
        if (target / "created").exists():
            execute("bash", HERE / "kind.sh", "down")


if __name__ == "__main__":
    main()

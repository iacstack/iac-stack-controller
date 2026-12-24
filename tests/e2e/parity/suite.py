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
from run import SCENARIOS  # noqa: E402  (the driver is executable from any directory)

CANDIDATE = "af0d649836f501a9d2e931a20eec309da84dc689"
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
    cases = list(selected or SCENARIOS)
    if engine == "tekton":
        if not selected:
            cases.extend(EXTRA)
        if "window" in cases and "impact" not in cases:
            cases.insert(cases.index("window"), "impact")
        if "quickstart" in cases:
            cases.append("helm-uninstall")
    return cases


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
    # A harness commit must not silently change the measured product.
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            "--quiet",
            CANDIDATE,
            "--",
            ".",
            ":(exclude)tests/e2e",
            ":(exclude).github/workflows/kind-parity.yml",
        ],
        check=True,
    )
    label = "iacstack-rfc005-007-" + engine + "-" + secrets.token_hex(4)
    target = args.output.resolve() / label
    target.mkdir(parents=True)
    env = os.environ | dict(
        D=str(target),
        LAB=label,
        KUBECONFIG=str(target / "kubeconfig"),
        CANDIDATE=CANDIDATE,
        PATH=str(target) + os.pathsep + os.environ["PATH"],
        IACSTACK_KIND_FAST_REQUEUE="1",
    )
    print("Kind lab", target, "candidate", CANDIDATE, flush=True)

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
        if args.operation == "regression":
            execute(sys.executable, "-Bu", HERE / "lab.py", "--engine", args.engine, *cases)
        else:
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

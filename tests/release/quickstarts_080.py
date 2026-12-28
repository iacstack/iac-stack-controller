# SPDX-License-Identifier: Apache-2.0
"""Replay the six generator profiles with local inputs. No cluster access."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "website/static/examples"


def check(cli, chart, expected="v0.8.0", *, kind_only=False):
    version = subprocess.check_output([cli, "version"], text=True).strip()
    if version != "kubectl-iacstack " + expected:
        raise ValueError(version)
    for engine in ("argo", "tekton"):
        for environment, storage in (("kind", "standard"), ("kubernetes", "lab-class"), ("eks", None)):
            if kind_only and environment != "kind":
                continue
            backend, tool = ("pvc", "opentofu") if storage else ("s3", "terraform")
            options = (["--storage-class", storage] if storage else
                       ["--region", "us-east-1", "--bucket", "iacstack-example-state",
                        "--state-prefix", "states/tekton-qs" if engine == "tekton" else "states"])
            if engine == "tekton":
                values = LAB / "tekton-lab" / (backend + "-values.yaml")
                name, account = ("tekton-hello", "qs-pvc") if storage else ("tekton-sg", "qs-s3")
                options += ["--scripts-repository", "https://github.com/example/quickstart.git",
                            "--scripts-path", "workflow", "--scripts-revision", "a" * 40,
                            "--runner-image", "ghcr.io/example/runner@sha256:" + "b" * 64]
            else:
                values = LAB / ("kind-lab/quickstart-values.yaml" if storage else "eks-lab/quickstart-values.yaml")
                name, account = (("iacstack-kind-review", "iacstack-quickstart") if storage
                                 else ("iacstack-manual-aws-sg", "iacstack-aws-sg"))
            subprocess.run(["helm", "template", "iacstack-controller", chart, "-n", "platform-system",
                            "-f", values], stdout=subprocess.DEVNULL, check=True)
            with tempfile.TemporaryDirectory() as tmp:
                def run(*args):
                    subprocess.run([cli, *args], cwd=tmp, check=True)
                run("generate", "workflow", "--engine", engine, "--tool", tool, "--name", name,
                    "--service-account", account, "--preset", "manual-approval",
                    "--backend", backend, *options, "--output", name)
                workflow = name + "/workflow.yaml"
                run("contract", "validate", workflow)
                run("contract", "test", workflow, *(["--case", "C09"] if engine == "tekton" else []))
            print("PASS offline", engine, environment, backend, tool)


if __name__ == "__main__":
    check(*(Path(arg).resolve() for arg in sys.argv[1:]))

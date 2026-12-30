# SPDX-License-Identifier: Apache-2.0
"""Exercise packaged assets on the local CPU. No distribution uploads."""
import os
import platform
import runpy
import subprocess
import sys
import zipfile
from pathlib import Path

from quickstarts_080 import check

ROOT = Path(__file__).resolve().parents[2]
VERSION = os.environ["VERSION"]
cli = runpy.run_path(str(ROOT / ".github/ci/release-cli.py"))


def prepare(base, arch):
    def git(ref):
        return subprocess.check_output(["git", "rev-parse", ref], text=True).strip()

    scope = dict(version=VERSION, candidateSHA=git("HEAD"), candidateTree=git("HEAD^{tree}"),
                 cliPlatforms=sorted(cli["SUPPORTED"]) if arch == "amd64" else ["linux/arm64"])
    cli["package"](ROOT, base, scope, os.environ.copy())
    print(cli["asset_hashes"](base, scope))
    path = base / "kubectl-plugin" / cli["filename"](VERSION, "linux/" + arch)
    binary = base / "kubectl-iacstack"
    with zipfile.ZipFile(path) as archive:
        binary.write_bytes(archive.read(binary.name))
    binary.chmod(0o700)
    chart = ROOT / "charts/iacstack-controller"
    subprocess.run(["helm", "lint", chart, "--strict"], check=True)
    subprocess.run(["helm", "package", chart, "--version", VERSION[1:], "--app-version", VERSION, "-d", base], check=True)
    archive = base / f"iacstack-controller-{VERSION[1:]}.tgz"
    subprocess.run(["bash", ROOT / ".github/ci/check-native-chart.sh", archive, VERSION], check=True)
    check(binary, archive, VERSION)


if __name__ == "__main__":
    target = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    if target != os.environ["ARCH"] or platform.system() != "Linux":
        raise ValueError("Native Linux runner required")
    folder = Path(os.environ["RUNNER_TEMP"])
    if sys.argv[1] == "prepare":
        prepare(folder, target)
    elif sys.argv[1] == "offline":
        check(folder / "kubectl-iacstack", folder / f"iacstack-controller-{VERSION[1:]}.tgz", VERSION)
    elif sys.argv[1] == "kind":
        from kind_085 import exercise
        exercise(folder, "argo", version_tag=VERSION, runtime=True)
    else:
        raise ValueError("Unknown test")

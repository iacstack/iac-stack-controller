# SPDX-License-Identifier: Apache-2.0
"""Build disposable diagnostic archives. No transport or publication."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import zipfile

import yaml

from hosted import scope
from package import ROOT, cli, encode, need, recipe, sha


def verify(bundle, source, chart):
    assets = cli["asset_hashes"](bundle, source)
    for target in source["cliPlatforms"]:
        path = bundle / "kubectl-plugin" / cli["filename"](source["version"], target)
        cli["verify_archive"](path, source, target, source["run"], source["attempt"])
    metadata = yaml.safe_load(subprocess.check_output(["helm", "show", "chart", chart]))
    need(metadata["version"] == source["version"][1:] and metadata["appVersion"] == source["version"]
         and metadata["name"] == "iacstack-controller", "Chart metadata differs")
    return dict(assets, chartSHA256=sha(chart))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--previous", required=True)
    args = parser.parse_args()
    os.chdir(ROOT)
    plan = recipe(args.version, args.previous, "diagnostic")
    before = scope()
    source = dict(before, cliPlatforms=plan["clients"], version=args.version)
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        folder = Path(tmp)
        bundle = folder / "bundle"
        bundle.mkdir()
        cli["package"](ROOT, bundle, source, os.environ)
        subprocess.run(["helm", "package", "charts/iacstack-controller", "--destination", bundle,
                        "--version", plan["chart"]["version"], "--app-version", args.version], check=True)
        chart, = bundle.glob("*.tgz")
        hashes = verify(bundle, source, chart)
        binary = folder / cli["executable"]("linux")
        with zipfile.ZipFile(bundle / "kubectl-plugin" / cli["filename"](args.version, "linux/amd64")) as archive:
            binary.write_bytes(archive.read(binary.name))
        binary.chmod(0o700)
        check = runpy.run_path(str(ROOT / "tests/release/quickstarts_080.py"))["check"]
        check(binary, chart, args.version, kind_only=True)
        need(scope() == before and hashes == verify(bundle, source, chart), "Diagnostic inputs changed")
        print(encode(dict(source=source, hashes=hashes, evidence="diagnostic-offline-kind-profiles",
                          publication="DISABLED", eks="NOT_RUN")).decode())


if __name__ == "__main__":
    main()

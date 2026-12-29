# SPDX-License-Identifier: Apache-2.0
"""Check all generator profiles and both Terraform/NGINX workflows."""
import re
import yaml
from pathlib import Path
import subprocess
import sys

from quickstarts_080 import LAB, check


def nginx(cli, chart):
    folder = LAB / "terraform-nginx"
    source = yaml.safe_load((folder / "stack-preview.yaml").read_text())["spec"]["sourceRef"]
    template = (folder / "workflow.yaml").read_text()
    if (not re.fullmatch("[a-f0-9]{40}", source["version"])
            or source["path"] != "examples/terraform-nginx"
            or template.count('revision=$(git -C /workspace/source rev-parse HEAD)') != 2
            or template.count("image: ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5") != 4):
        raise ValueError("Check the pinned Git module, both revision checks and all four runner images")
    for engine, path in (("Argo", folder), ("Tekton", folder / "tekton")):
        subprocess.run(["helm", "template", "iacstack-controller", chart, "-n", "iacstack-system",
                        "-f", path / "values.yaml"], stdout=subprocess.DEVNULL, check=True)
        subprocess.run([cli, "contract", "validate", path / "workflow.yaml"], check=True)
        if engine == "Tekton":
            subprocess.run([cli, "contract", "test", path / "workflow.yaml"], check=True)
        print(f"PASS offline {engine} NGINX with Terraform")


if __name__ == "__main__":
    plugin, package = map(Path, sys.argv[1:])
    check(plugin, package, "v0.8.5")
    nginx(plugin, package)

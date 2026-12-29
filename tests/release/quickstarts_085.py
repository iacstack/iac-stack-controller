# SPDX-License-Identifier: Apache-2.0
"""Check all generator profiles and the Kind and EKS Terraform workflows."""
import re
import yaml
from pathlib import Path
import subprocess
import sys

from quickstarts_080 import LAB, check


def nginx(cli, chart):
    folder = LAB / "terraform-nginx"
    source = yaml.safe_load((folder / "stack-preview.yaml").read_text())["spec"]["sourceRef"]
    scripts = LAB.parents[2] / "scripts"
    template = (folder / "workflow.yaml").read_text()
    if (not re.fullmatch("[a-f0-9]{40}", source["version"])
            or source["path"] != "examples/terraform-nginx"
            or "check_revision" not in (scripts / "runner/checkout.sh").read_text()
            or "check_revision" not in (scripts / "terraform/apply.sh").read_text()
            or re.findall(r"(?m)^ +image: (.+)$", template) != [
                "ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5"] * 7):
        raise ValueError("Check the pinned Git module, both revision checks and the checkout and runner images")
    eks = LAB / "terraform-eks"
    for profile, path in (("Kind Argo", folder), ("Kind Tekton", folder / "tekton"),
                          ("EKS Argo", eks / "argo"), ("EKS Tekton", eks / "tekton")):
        subprocess.run(["helm", "template", "iacstack-controller", chart, "-n", "iacstack-system",
                        "-f", path / "values.yaml"], stdout=subprocess.DEVNULL, check=True)
        subprocess.run([cli, "contract", "validate", path / "workflow.yaml"], check=True)
        subprocess.run([cli, "contract", "test", path / "workflow.yaml"], check=True)
        print(f"PASS offline {profile} with Terraform")


if __name__ == "__main__":
    plugin, package = map(Path, sys.argv[1:])
    check(plugin, package, "v0.8.5")
    nginx(plugin, package)

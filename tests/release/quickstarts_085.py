# SPDX-License-Identifier: Apache-2.0
"""Check all generator profiles and the reviewed Terraform/NGINX template."""
import hashlib
from pathlib import Path
import subprocess
import sys

from quickstarts_080 import LAB, check


def nginx(cli, chart):
    folder = LAB / "terraform-nginx"
    records = subprocess.check_output(["sha256sum", "main.tf", "index.html"], cwd=folder)
    template = (folder / "workflow.yaml").read_text()
    if (template.count("revision=" + hashlib.sha256(records).hexdigest()) != 2
            or template.count("image: ghcr.io/iacstack/iacstack-runner-terraform:v0.8.5") != 4):
        raise ValueError("Check both module digests and all four runner images")
    subprocess.run(["helm", "template", "iacstack-controller", chart, "-n", "platform-system",
                    "-f", folder / "values.yaml"], stdout=subprocess.DEVNULL, check=True)
    subprocess.run([cli, "contract", "validate", folder / "workflow.yaml"], check=True)
    print("PASS offline Argo NGINX with Terraform")


if __name__ == "__main__":
    plugin, package = map(Path, sys.argv[1:])
    check(plugin, package, "v0.8.5")
    nginx(plugin, package)

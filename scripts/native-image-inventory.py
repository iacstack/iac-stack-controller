#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Record installed packages before assembling paired sources. No publication."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import uuid

from source_artifact_inventory import FlatExport, require

root = Path(__file__).resolve().parents[1]
verify = runpy.run_path(str(root / "scripts/verify-upstream-source-artifacts.py"))
docker, state = verify["docker"], verify["container_state"]


def inventory(target, config, arch):
    image = "iacstack-" + target + ":v0.8.6"
    info, = json.loads(docker("image", "inspect", image))
    require(info["Id"] == config and info["Architecture"] == arch and info["Os"] == "linux",
            "Native image identity mismatch")
    token = uuid.uuid4().hex
    cid = docker("create", "--pull=never", "--network", "none", "--read-only",
                 "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                 "--label", verify["LABEL"] + "=" + token, image).decode().strip()
    require(verify["HEX"].fullmatch(cid), "Unexpected container ID")
    try:
        state(cid, token, image)
        require(json.loads(docker("inspect", cid))[0]["Image"] == config, "Container image changed")
        with tempfile.TemporaryFile() as stream:
            subprocess.run(["docker", "export", cid], stdout=stream, timeout=180, check=True,
                           preexec_fn=verify["limited_export"])
            stream.seek(0)
            reader = FlatExport(stream)
        packages = reader.packages(arch=arch)
        legal = verify["check_notices"](reader, root)
        return dict(target=target, platform="linux/" + arch, config=config,
                    packages=packages, notices=legal, revision=os.environ["GITHUB_SHA"])
    finally:
        state(cid, token, image)
        docker("rm", "--volumes", cid)


if __name__ == "__main__":
    name, digest = sys.argv[1:]
    require(name in ("controller", "runner-terraform", "runner-opentofu", "runner-ansible"), "Unknown image")
    data = inventory(name, digest, os.environ["ARCH"])
    path = Path(os.environ["RUNNER_TEMP"]) / (name + "-inventory.json")
    raw = json.dumps(data, sort_keys=True, indent=2).encode()
    with path.open("xb") as out:
        out.write(raw)
    print(path.name, len(data["packages"]), "packages", hashlib.sha256(raw).hexdigest())

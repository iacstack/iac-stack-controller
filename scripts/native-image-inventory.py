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
    image = "iacstack-" + target + ":" + os.environ["VERSION"]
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
            binaries = ["usr/local/bin/" + name for name in ("terraform", "tofu", "iacstack")]
            if target != "controller":
                binaries.append("usr/local/bin/kubectl")
            inputs = {}
            if target != "controller":
                inputs["runtime.py"] = root / "scripts/reference/runtime.py"
                if target == "runner-ansible":
                    inputs["ansible.lock"] = root / "licensing/native/ansible.lock"
                    inputs["ansible-alt.lock"] = root / "scripts/reference/ansible-alt.lock"
                else:
                    inputs["archives.json"] = root / "scripts/reference/archives.json"
            reader = FlatExport(stream, binaries + ["usr/share/iacstack/" + name for name in inputs])
        for name, path in inputs.items():
            require(reader.digest("usr/share/iacstack/" + name) == hashlib.sha256(path.read_bytes()).hexdigest(),
                    "Runtime input mismatch: " + name)
        packages = reader.packages(arch=arch)
        expected = json.loads((root / "licensing/native/systems.json").read_bytes())
        baseline = expected["packages"][arch + "/" + target]
        if packages != baseline:
            # Only validated Debian package identities and copyright digests.
            previous = {row["package"]: row for row in baseline}
            for row in packages:
                if previous.pop(row["package"], None) != row:
                    print("Debian delta", arch, target, json.dumps(row, sort_keys=True), flush=True)
            for name in sorted(previous):
                print("Debian absent", arch, target, name, flush=True)
        require(packages == baseline, "Installed Debian inventory differs")
        legal = verify["check_notices"](reader, root)
        hashes = {p: reader.digest(p) for p in binaries if reader.digest(p)}
        if target != "controller":
            require(hashes.get(binaries[2]), "Missing runner CLI")
            hashes["usr/share/licenses/iacstack/kubectl-NOTICES.txt"] = hashlib.sha256(
                reader.read("usr/share/licenses/iacstack/kubectl-NOTICES.txt") or b"").hexdigest()
            verify["check_kubectl"](hashes, arch, root)
        if target in ("runner-terraform", "runner-opentofu"):
            engine = target.removeprefix("runner-")
            observed = json.loads((root / "licensing/native/observed-images.json").read_bytes())
            row, = [r for r in observed["engines"] if r["engine"] == engine and r["verifiedPlatform"] == "linux/" + arch]
            # Engine hashes are checked on the prepared payload before running the offline lifecycle.
            require(not any(p in reader.types for p in binaries[:2]), "Unexpected preinstalled engine")
            notice = reader.read("usr/share/licenses/iacstack/engines/" + engine + "-NOTICES.txt")
            require(notice and hashlib.sha256(notice).hexdigest() == row["noticeBundleSHA256"], "Notice hash differs")
        return dict(binaries=hashes, target=target, platform="linux/" + arch, config=config,
                    packages=packages, notices=legal, revision=os.environ["GITHUB_SHA"])
    finally:
        state(cid, token, image)
        docker("rm", "--volumes", cid)


if __name__ == "__main__":
    name, digest, *evidence = sys.argv[1:]
    require(name in ("controller", "runner-terraform", "runner-opentofu", "runner-ansible"), "Unknown image")
    data = inventory(name, digest, os.environ["ARCH"])
    if name in ("runner-terraform", "runner-opentofu"):
        observed, = evidence
        tool = "terraform" if name == "runner-terraform" else "tofu"
        value, path = Path(observed).read_text().split()
        require(verify["HEX"].fullmatch(value) and path == "/tmp/attempt/payload/bin/" + tool,
                "Missing verified runtime executable")
        data["runtimeBinarySHA256"] = value
    else:
        require(not evidence, "Unexpected runtime evidence")
    path = Path(os.environ["RUNNER_TEMP"]) / (name + "-inventory.json")
    raw = json.dumps(data, sort_keys=True, indent=2).encode()
    with path.open("xb") as out:
        out.write(raw)
    print(path.name, len(data["packages"]), "packages", hashlib.sha256(raw).hexdigest())

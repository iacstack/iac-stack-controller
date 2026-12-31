# SPDX-License-Identifier: Apache-2.0
"""Anonymous registry reads. No execution of foreign-architecture binaries."""
import json
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

oci = runpy.run_path(str(Path(__file__).with_name("native-oci.py")))
need = oci["need"]
root = Path(sys.argv[1])
receipt = json.loads(Path(sys.argv[2]).read_bytes())
native = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/release_profile.py"))["native"]
need(receipt["version"] == os.environ["VERSION"] and native(receipt["version"]), "Wrong release")
need(set(receipt["digests"]) == set(oci["TARGETS"]) | {"chart"}, "Incomplete promotion")
with tempfile.TemporaryDirectory() as directory:
    home = Path(directory)
    env = dict(PATH=os.environ["PATH"], HOME=directory, DOCKER_CONFIG=directory)
    auth = home / "config.json"
    auth.write_text('{"auths":{}}')

    def run(*args):
        return subprocess.check_output(args, env=env)

    for target in oci["TARGETS"]:
        ref = "ghcr.io/iacstack/iacstack-" + target
        expected = receipt["digests"][target]
        tag = ref + ":" + receipt["version"]
        desc = json.loads(run("oras", "manifest", "fetch", "--descriptor", tag))
        need(desc["digest"] == expected, "Anonymous tag digest mismatch")
        layout = home / target
        run("oras", "cp", "--to-oci-layout", ref + "@" + expected, str(layout) + ":checked")
        for arch in oci["ARCHES"]:
            config, _ = oci["inspect"](layout, arch, joined=True, expected=expected,
                                       revision=receipt["source_sha"], pulled=True)
            local = "iacstack-review-" + target + ":" + arch
            run("skopeo", "--override-arch", arch, "copy", "oci:" + str(layout) + ":checked", "docker-daemon:" + local)
            info, = json.loads(run("docker", "inspect", local))
            need(info["Id"] == config and info["Architecture"] == arch, "Wrong pulled config")
            if target != "controller":
                cid = run("docker", "create", "--pull", "never", "--platform", "linux/" + arch, local).decode().strip()
                try:
                    dest = home / (target + "-" + arch)
                    run("docker", "cp", cid + ":/usr/local/bin/iacstack", dest)
                    folder = "acceptance-cli" if arch == "amd64" else "acceptance-cli-arm64"
                    if sys.argv[3:] == ["--hosted"]:
                        inventory = root / "bundle/native" / arch / (target + "-inventory.json")
                        accepted = json.loads(inventory.read_bytes())["binaries"]["usr/local/bin/iacstack"]
                        need(hashlib.sha256(dest.read_bytes()).hexdigest() == accepted, "Published CLI differs")
                    else:
                        need(dest.read_bytes() == (root / folder / "iacstack").read_bytes(), "Published CLI differs")
                    if receipt["version"] == "v0.9.0":
                        folder = root / "bundle/native" / arch
                        accepted = json.loads((folder / (target + "-inventory.json")).read_bytes())["binaries"]
                        for name in ("usr/local/bin/kubectl", "usr/share/licenses/iacstack/kubectl-NOTICES.txt"):
                            run("docker", "cp", cid + ":/" + name, dest)
                            need(hashlib.sha256(dest.read_bytes()).hexdigest() == accepted[name],
                                 "Published kubectl or notices differ")
                finally:
                    run("docker", "rm", cid)
            print("Verified", tag, arch, config)

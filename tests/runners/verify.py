# SPDX-License-Identifier: Apache-2.0
"""Check a disposable runner build without accessing the registry or release store."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import uuid

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "scripts"))
from source_artifact_inventory import FlatExport, require

verify = runpy.run_path(str(root / "scripts/verify-upstream-source-artifacts.py"))
docker, state = verify["docker"], verify["container_state"]
TARGETS = ("runner-ansible", "runner-terraform", "runner-opentofu")
TAG = "runner-v0.1.0"


def identity(target, version):
    require(target in TARGETS and re.fullmatch(r"runner-v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)",
                                               version, re.ASCII), "Expected independent runner version")
    return "iacstack-" + target + ":" + version


def source_scope(target):
    require(target in TARGETS, "Unknown target")
    collector = runpy.run_path(str(root / "scripts/collect-native-runner-sources.py"))
    index = collector["delivery_index"](collector["ROOT"])
    keys = [cpu + "/" + target for cpu in ("amd64", "arm64")]
    packages = [item for key in keys for item in index["expectedArtifacts"][key]]
    pairs = {(s["sourcePackage"], s["sourceVersion"]) for row in packages
             for s in (row, *row["builtUsing"], *row["staticBuiltUsing"])}
    components = [c for c in index["components"] if target in c["targets"]]
    require(pairs == {(c["sourcePackage"], c["sourceVersion"]) for c in components},
            "Incomplete Debian sources")
    files = [row for row in index["files"] if target in row["targets"]]
    require({path for c in components for path in c["sourceFiles"]} ==
            {r["path"] for r in files if r.get("kind") == "debian-source-file"},
            "Debian source mismatch")
    return files


# Same native BuildKit checks as native-oci.py, with the independent version label.
def inspect(folder, arch, revision, version):
    def blob(desc, parse=True):
        digest = desc["digest"]
        require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid digest")
        path = folder / "blobs/sha256" / digest[7:]
        with path.open("rb") as stream:
            require(path.stat().st_size == desc["size"] and hashlib.file_digest(stream, "sha256").hexdigest() == digest[7:],
                 "OCI blob mismatch")
        if parse:
            return json.loads(path.read_bytes())

    root, = json.loads((folder / "index.json").read_bytes())["manifests"]
    descriptors = blob(root)["manifests"]
    native, = [d for d in descriptors if d.get("platform", {}).get("architecture") == arch]
    require(native["platform"]["os"] == "linux", "Wrong OS")
    runtime = blob(native)
    config = blob(runtime["config"])
    require(config["os"] == "linux" and config["architecture"] == arch, "Wrong config platform")
    labels = config["config"]["Labels"]
    require(labels["org.opencontainers.image.revision"] == revision
         and labels["org.opencontainers.image.version"] == version, "Image identity mismatch")
    for layer in runtime["layers"]:
        blob(layer, False)
    proofs = set()
    for entry in descriptors:
        if entry == native:
            continue
        a = entry["annotations"]
        require(a["vnd.docker.reference.type"] == "attestation-manifest" and
             a["vnd.docker.reference.digest"] == native["digest"], "Unexpected manifest")
        manifest = blob(entry)
        blob(manifest["config"])
        for layer in manifest["layers"]:
            require(layer["mediaType"] == "application/vnd.in-toto+json", "Expected in-toto layer")
            statement = blob(layer)
            require(any(s["digest"].get("sha256") == native["digest"][7:] for s in statement["subject"]),
                 "Wrong subject")
            kind, content = statement["predicateType"], statement["predicate"]
            if kind == "https://spdx.dev/Document" and content.get("spdxVersion") and content.get("packages"):
                proofs.add("sbom")
            if kind == "https://slsa.dev/provenance/v1" and content.get("buildDefinition") and content.get("runDetails"):
                proofs.add("provenance")
    require(proofs == {"sbom", "provenance"}, "Missing SBOM or provenance")
    return runtime["config"]["digest"], descriptors



def inventory(target, config, arch, image):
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
            reader = FlatExport(stream, binaries)
        packages = reader.packages(arch=arch)
        expected = json.loads((root / "licensing/native/systems.json").read_bytes())
        require(packages == expected["packages"][arch + "/" + target], "Installed Debian inventory differs")
        legal = verify["check_notices"](reader, root)
        hashes = {p: reader.digest(p) for p in binaries if reader.digest(p)}
        require(hashes.get(binaries[2]), "Missing runner CLI")
        if target in ("runner-terraform", "runner-opentofu"):
            engine = target.removeprefix("runner-")
            observed = json.loads((root / "licensing/native/observed-images.json").read_bytes())
            row, = [r for r in observed["engines"] if r["engine"] == engine and r["verifiedPlatform"] == "linux/" + arch]
            require(hashes.get(binaries[int(engine == "opentofu")]) == row["binarySHA256"], "Engine hash differs")
            notice = reader.read("usr/share/licenses/iacstack/engines/" + engine + "-NOTICES.txt")
            require(notice and hashlib.sha256(notice).hexdigest() == row["noticeBundleSHA256"], "Notice hash differs")
        return len(packages), legal
    finally:
        state(cid, token, image)
        docker("rm", "--volumes", cid)



if __name__ == "__main__":
    target, arch, mode = sys.argv[1:]
    image = identity(target, TAG)
    require(arch in ("amd64", "arm64"), "Unsupported CPU")
    layout = Path(os.environ["RUNNER_TEMP"]) / target
    config, descriptors = inspect(layout, arch, os.environ["GITHUB_SHA"], TAG)
    if mode == "config":
        print(config)
    elif mode == "inventory":
        packages, legal = inventory(target, config, arch, image)
        print(target, arch, "packages", packages, "notices", legal, "source inputs", len(source_scope(target)))
        print("Verified native manifest", descriptors[0]["digest"], "config", config)
    else:
        raise ValueError("Unsupported verification step")

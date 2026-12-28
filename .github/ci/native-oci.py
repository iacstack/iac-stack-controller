# SPDX-License-Identifier: Apache-2.0
"""Check BuildKit output and assemble descriptors only after both native runs."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys


def need(value, message):
    if not value:
        raise ValueError(message)


def inspect(folder, arch):
    def blob(desc, parse=True):
        digest = desc["digest"]
        need(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid digest")
        path = folder / "blobs/sha256" / digest[7:]
        with path.open("rb") as stream:
            need(path.stat().st_size == desc["size"] and hashlib.file_digest(stream, "sha256").hexdigest() == digest[7:],
                 "OCI blob mismatch")
        if parse:
            return json.loads(path.read_bytes())

    root, = json.loads((folder / "index.json").read_bytes())["manifests"]
    descriptors = blob(root)["manifests"]
    native, = [d for d in descriptors if d.get("platform", {}).get("architecture") == arch]
    need(native["platform"]["os"] == "linux", "Wrong OS")
    runtime = blob(native)
    config = blob(runtime["config"])
    need(config["os"] == "linux" and config["architecture"] == arch, "Wrong config platform")
    labels = config["config"]["Labels"]
    need(labels["org.opencontainers.image.revision"] == os.environ["GITHUB_SHA"]
         and labels["org.opencontainers.image.version"] == "v0.8.6", "Image identity mismatch")
    for layer in runtime["layers"]:
        blob(layer, False)
    proofs = set()
    for entry in descriptors:
        if entry == native:
            continue
        a = entry["annotations"]
        need(a["vnd.docker.reference.type"] == "attestation-manifest" and
             a["vnd.docker.reference.digest"] == native["digest"], "Unexpected manifest")
        manifest = blob(entry)
        blob(manifest["config"])
        for layer in manifest["layers"]:
            need(layer["mediaType"] == "application/vnd.in-toto+json", "Expected in-toto layer")
            statement = blob(layer)
            need(any(s["digest"].get("sha256") == native["digest"][7:] for s in statement["subject"]),
                 "Wrong subject")
            kind, content = statement["predicateType"], statement["predicate"]
            if kind == "https://spdx.dev/Document" and content.get("spdxVersion") and content.get("packages"):
                proofs.add("sbom")
            if kind == "https://slsa.dev/provenance/v1" and content.get("buildDefinition") and content.get("runDetails"):
                proofs.add("provenance")
    need(proofs == {"sbom", "provenance"}, "Missing SBOM or provenance")
    return runtime["config"]["digest"], descriptors


if __name__ == "__main__":
    layout, cpu = Path(sys.argv[1]), sys.argv[2]
    digest, entries = inspect(layout, cpu)
    print(digest)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as output:
        print(layout.name, cpu, digest, json.dumps(entries), file=output)

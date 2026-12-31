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


def inspect(folder, arch, *, version=None, revision=None, joined=False, expected=None, pulled=False):
    def blob(desc, parse=True):
        digest = desc["digest"]
        need(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid digest")
        path = folder / "blobs/sha256" / digest[7:]
        with path.open("rb") as stream:
            need(path.stat().st_size == desc["size"] and hashlib.file_digest(stream, "sha256").hexdigest() == digest[7:],
                 "OCI blob mismatch")
        if parse:
            return json.loads(path.read_bytes())

    index = json.loads((folder / "index.json").read_bytes())
    roots = index["manifests"]
    if pulled:
        # ORAS 1.2.3 also lists the downloaded index's children in the local layout.
        # Bind the same tag skopeo opens. Private build layouts still require one root.
        need(joined and expected and index.get("schemaVersion") == 2, "Expected a pinned ORAS index")
        tagged = [d for d in roots if d.get("annotations", {}).get("org.opencontainers.image.ref.name") == "checked"]
        need(len(tagged) == 1 and tagged[0].get("mediaType") == MEDIA, "Missing or ambiguous checked index")
        root = tagged[0]
    else:
        root, = roots
    if expected is not None:
        need(root["digest"] == expected, "Unexpected OCI index")
    descriptors = blob(root)["manifests"]
    if pulled:
        # The digest binds the complete child set. Accept no aliases, duplicates or other roots.
        extras = [encode(d) for d in roots if d is not root]
        need(not extras or sorted(extras) == sorted(map(encode, descriptors)),
             "Unexpected ORAS layout descriptors")
    if joined:
        parts = {}
        for cpu in ARCHES:
            image, = [d for d in descriptors if d.get("platform", {}).get("architecture") == cpu]
            parts[cpu] = [image] + [d for d in descriptors if
                d.get("annotations", {}).get("vnd.docker.reference.digest") == image["digest"]]
        need("sha256:" + hashlib.sha256(combine(parts)).hexdigest() == root["digest"],
             "Non-canonical or extra manifest")
        descriptors = parts[arch]
    native, = [d for d in descriptors if d.get("platform", {}).get("architecture") == arch]
    need(native["platform"]["os"] == "linux", "Wrong OS")
    runtime = blob(native)
    config = blob(runtime["config"])
    need(config["os"] == "linux" and config["architecture"] == arch, "Wrong config platform")
    labels = config["config"]["Labels"]
    need(labels["org.opencontainers.image.revision"] == (revision or os.environ["GITHUB_SHA"])
         and labels["org.opencontainers.image.version"] == (version or os.environ["VERSION"]), "Image identity mismatch")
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


TARGETS = ("controller", "runner-terraform", "runner-opentofu", "runner-ansible")
ARCHES = ("amd64", "arm64")
MEDIA = "application/vnd.oci.image.index.v1+json"


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def combine(parts):
    need(set(parts) == set(ARCHES), "Missing native result")
    result = []
    for arch in ARCHES:
        descriptors = parts[arch]
        runtime, = [d for d in descriptors if d.get("platform", {}).get("os") == "linux"]
        need(runtime["platform"]["architecture"] == arch, "Architecture mismatch")
        need(len(descriptors) > 1 and all(d == runtime or (
            d["annotations"]["vnd.docker.reference.digest"] == runtime["digest"]
            and d["annotations"]["vnd.docker.reference.type"] == "attestation-manifest")
            for d in descriptors), "Missing or mismatched proof")
        result.extend(descriptors)
    need(len({d["digest"] for d in result}) == len(result), "Duplicate descriptor")
    return encode(dict(schemaVersion=2, mediaType=MEDIA, manifests=result))


def assemble(base, destination, *, revision=None):
    """Join two private layouts, retaining the original verified layers and proofs."""
    import shutil
    for target in TARGETS:
        dest = destination / target
        blobs = dest / "blobs/sha256"
        blobs.mkdir(parents=True, exist_ok=False)
        parts = {}
        for arch in ARCHES:
            folder = base / arch / target
            _, entries = inspect(folder, arch, revision=revision)
            parts[arch] = sorted(entries, key=lambda d: d.get("platform", {}).get("os") != "linux")
            for item in (folder / "blobs/sha256").iterdir():
                need(item.is_file() and not item.is_symlink() and re.fullmatch("[a-f0-9]{64}", item.name),
                     "Unexpected blob")
                path = blobs / item.name
                if not path.exists():
                    shutil.copyfile(item, path)
                    with path.open("rb") as stream:
                        need(hashlib.file_digest(stream, "sha256").hexdigest() == path.name, "Copy mismatch")
        raw = combine(parts)
        key = hashlib.sha256(raw).hexdigest()
        (blobs / key).write_bytes(raw)
        root = dict(mediaType=MEDIA, digest="sha256:" + key, size=len(raw))
        (dest / "index.json").write_bytes(encode(dict(schemaVersion=2, manifests=[root])))
        (dest / "oci-layout").write_bytes(encode(dict(imageLayoutVersion="1.0.0")))
        print(target, root["digest"])


if __name__ == "__main__":
    if sys.argv[1] == "assemble":
        assemble(Path(sys.argv[2]), Path(sys.argv[3]))
    elif sys.argv[1] == "preview":
        reports = {a: json.loads(os.environ[a.upper()]) for a in ARCHES}
        for name in TARGETS:
            raw = combine({a: reports[a][name] for a in ARCHES})
            print(name, "sha256:" + hashlib.sha256(raw).hexdigest(), raw.decode())
    elif sys.argv[1] == "report":
        folder = Path(os.environ["RUNNER_TEMP"])
        cpu = os.environ["ARCH"]
        items = {name: inspect(folder / name, cpu)[1] for name in TARGETS}
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            print(cpu + "=" + encode(items).decode(), file=output)
    else:
        folder = Path(sys.argv[1])
        print(inspect(folder, sys.argv[2], joined=(folder.parent / "manifest.json").is_file())[0])

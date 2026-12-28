# SPDX-License-Identifier: Apache-2.0
"""Offline distribution planning. No credentials, upload, build or authorization API."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import runpy
import subprocess

spec = importlib.util.spec_from_file_location("cli", Path(__file__).with_name("release-cli.py"))
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

source = runpy.run_path(str(Path(__file__).with_name("release-source.py")))
native = runpy.run_path(str(Path(__file__).with_name("native-oci.py")))

ROOT = "ghcr.io/iacstack/"
IMAGES = ("controller", "runner-terraform", "runner-opentofu", "runner-ansible")
ARCHES = ("amd64", "arm64")
NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = re.compile(rf"(v{NUMBER}\.{NUMBER}\.{NUMBER})(-rc\.[1-9][0-9]*)?")
CHECKS = {"sources", "licenses", "notices", "sbom", "provenance", "security",
          "publicContent", "acceptance", "native-amd64", "native-arm64"}


def require(ok):
    if not ok:
        raise ValueError("Distribution identity or review mismatch")


def channel(version):
    match = VERSION.fullmatch(version)
    require(match and len("source-" + version) <= 128)
    return match[1], "rc" if match[2] else "stable"


def fingerprint(record):
    raw = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def blob(layout, digest):
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest))
    path = layout / "blobs/sha256" / digest[7:]
    require(path.resolve() == path.absolute() and cli.checksum(path) == digest[7:])
    return json.loads(path.read_bytes())


def verify_images(layout, root, digest, revision, base):
    parts, selected = {}, {}
    for arch in ARCHES:
        runtime, = [d for d in root["manifests"] if d.get("platform", {}).get("architecture") == arch]
        child = blob(layout, runtime["digest"])
        config = blob(layout, child["config"]["digest"])
        require(config["architecture"] == arch and config["os"] == "linux")
        labels = config["config"]["Labels"]
        require(labels["org.opencontainers.image.revision"] == revision and
                labels["org.opencontainers.image.version"] == base)
        for layer in child["layers"]:
            require(re.fullmatch("sha256:[0-9a-f]{64}", layer["digest"]))
            require(cli.checksum(layout / "blobs/sha256" / layer["digest"][7:]) == layer["digest"][7:])
        selected[arch] = runtime["digest"]
        parts[arch] = [runtime]
        proofs = set()
        for entry in root["manifests"]:
            if entry.get("annotations", {}).get("vnd.docker.reference.digest") != runtime["digest"]:
                continue
            parts[arch].append(entry)
            proof = blob(layout, entry["digest"])
            blob(layout, proof["config"]["digest"])
            for layer in proof["layers"]:
                require(layer["mediaType"] == "application/vnd.in-toto+json")
                statement = blob(layout, layer["digest"])
                require(any(s["digest"].get("sha256") == runtime["digest"][7:] for s in statement["subject"]))
                kind, data = statement["predicateType"], statement["predicate"]
                if kind == "https://spdx.dev/Document" and data.get("spdxVersion") and data.get("packages"):
                    proofs.add("sbom")
                if kind == "https://slsa.dev/provenance/v1" and data.get("buildDefinition") and data.get("runDetails"):
                    proofs.add("provenance")
        require(proofs == {"sbom", "provenance"})
    require("sha256:" + hashlib.sha256(native["combine"](parts)).hexdigest() == digest)
    return selected


def inspect(bundle, scope, run, attempt):
    """Recheck an already qualified bundle. Only explicit public identities leave here."""
    version = scope["version"]
    base, kind = channel(version)
    source["check"](bundle, bundle / "manifest.json")
    require(set(cli.platforms(scope)) == cli.SUPPORTED)
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    require(manifest["version"] == version and manifest["source_sha"] == scope["candidateSHA"]
            and manifest["source_tree"] == scope["candidateTree"])
    require(set(manifest["digests"]) == set(IMAGES) | {"chart"})
    assets = cli.asset_hashes(bundle, scope)
    for target in cli.SUPPORTED:
        path = bundle / "kubectl-plugin" / cli.filename(version, target)
        cli.verify_archive(path, scope, target, run, attempt)
    digests = dict(manifest["digests"])
    platforms = {}
    for name, digest in digests.items():
        layout = bundle / ("source-oci" if name == "source" else name)
        index = json.loads((layout / "index.json").read_bytes())
        require([entry["digest"] for entry in index["manifests"]] == [digest])
        root = blob(layout, digest)
        if name in IMAGES:
            platforms[name] = verify_images(layout, root, digest, scope["candidateSHA"], base)
        else:
            chart = bundle / f"iacstack-controller-{version[1:]}.tgz"
            checksum = cli.checksum(chart)
            require(checksum == manifest["chart_archive_sha256"])
            layer, = root["layers"]
            require(layer["digest"] == "sha256:" + checksum and
                    layer["mediaType"] == "application/vnd.cncf.helm.chart.content.v1.tar+gzip")
            require(cli.checksum(layout / "blobs/sha256" / checksum) == checksum)
            metadata = subprocess.check_output(["helm", "show", "chart", chart], text=True)
            for field, value in (("version", version[1:]), ("appVersion", version),
                                 ("name", "iacstack-controller")):
                require(re.findall("^" + field + ": (.+)$", metadata, re.M) == [value])
    digests["source"] = manifest["source_oci_digest"]
    return dict(version=version, channel=kind, scope=fingerprint(scope), run=run, attempt=attempt,
                revision=scope["candidateSHA"], tree=scope["candidateTree"],
                manifest=cli.checksum(bundle / "manifest.json"), assets=assets,
                digests=digests, platforms=platforms)


def promotion(rc, stable):
    """Allow only image reuse across channels. Each full distribution gets its own review."""
    base, kind = channel(rc["version"])
    require(kind == "rc" and stable["version"] == base)
    require(rc["revision"] == stable["revision"] and rc["tree"] == stable["tree"])
    require(rc["platforms"] == stable["platforms"])
    require(all(rc["digests"][key] == stable["digests"][key] for key in IMAGES))
    require(rc["digests"]["chart"] != stable["digests"]["chart"])
    return {key: ROOT + "iacstack-" + key + "@" + rc["digests"][key] for key in IMAGES}


def match_producers(packet, producers):
    """Compare independently authenticated native job outputs with the accepted index."""
    require(set(producers) == set(ARCHES))
    for arch in ARCHES:
        require(producers[arch] == dict(
            scope=packet["scope"], run=packet["run"], attempt=packet["attempt"],
            platform="linux/" + arch, revision=packet["revision"], tree=packet["tree"],
            manifests={name: packet["platforms"][name][arch] for name in IMAGES}))


def plan(packet, review, existing, producers, previous=None):
    """review is a projection from an independently authenticated gate, never a PR input."""
    match_producers(packet, producers)
    version = packet["version"]
    _, kind = channel(version)
    require(kind == packet["channel"] and review["channel"] == kind)
    require(review["approved"] is True and review["packet"] == fingerprint(dict(distribution=packet, checks=review["checks"],
                                                              previous=review["previous"])))
    require(set(review["checks"]) == CHECKS and all(
        re.fullmatch("[0-9a-f]{64}", value) for value in review["checks"].values()))
    require(review["previous"] == (fingerprint(previous) if previous is not None else None))
    reuse = promotion(previous, packet) if previous is not None else {}
    refs = {ROOT + "iacstack-controller:source-" + version: packet["digests"]["source"]}
    for key in IMAGES:
        refs[ROOT + "iacstack-" + key + ":" + version] = packet["digests"][key]
    refs[ROOT + "charts/iacstack-controller:" + version[1:]] = packet["digests"]["chart"]
    destinations = {**refs, "refs/tags/" + version: packet["revision"],
                    **{version + "/" + k: v for k, v in packet["assets"].items()}}
    # Require a positive probe or confirmed absence for every destination.
    require(set(existing) == set(destinations))
    require(all(existing[k] in (None, v) for k, v in destinations.items()))
    return dict(source=next(iter(refs.items())), copies=list(refs.items())[1:], reuse=reuse,
                gitTag=version, revision=packet["revision"], assets=packet["assets"], prerelease=kind == "rc",
                makeLatest="false",
                skip=sorted(k for k, v in existing.items() if v is not None))

def finalize(staged, observed):
    """Latest is a separate decision after exact anonymous reads of public material."""
    expected = dict([staged["source"], *staged["copies"]])
    require(observed == dict(refs=expected, assets=staged["assets"], gitTag=staged["gitTag"],
                             revision=staged["revision"], prerelease=staged["prerelease"]))
    require(staged["prerelease"] is (channel(staged["gitTag"])[1] == "rc"))
    return dict(tag_name=staged["gitTag"], prerelease=staged["prerelease"],
                make_latest="false" if staged["prerelease"] else "true")

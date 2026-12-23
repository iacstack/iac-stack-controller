#!/usr/bin/env python3
"""Package, validate and verify the exact source paired with release artifacts."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

TYPE = "application/vnd.iacstack.corresponding-source.v1"
MANIFEST_TYPE = "application/vnd.oci.image.manifest.v1+json"
ROOT = Path(__file__).resolve().parents[2]


class SourceBlocked(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise SourceBlocked(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def metadata(path):
    data = json.loads(path.read_text())
    for key in ["source_sha", "source_tree"]:
        require(re.fullmatch(r"[0-9a-f]{40}", data.get(key, "")), "Invalid " + key)
    require(re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(alpha|beta|rc)\.(0|[1-9][0-9]*))?", data.get("version", "")), "Invalid version")
    require(re.fullmatch(r"[A-Za-z0-9._-]+_source\.tar\.gz", data.get("source_archive", "")), "Invalid source filename")
    require(re.fullmatch(r"[0-9a-f]{64}", data.get("source_archive_sha256", "")), "Invalid source hash")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", data.get("source_oci_digest", "")), "Invalid source OCI digest")
    return data


def archive_check(path, data):
    require(path.is_file() and not path.is_symlink(), "Missing source archive or symlink")
    require(sha(path) == data["source_archive_sha256"], "Source archive hash differs")
    with tarfile.open(path, "r:gz") as source:
        for key, field in [("SOURCE_REVISION", "source_sha"), ("SOURCE_VERSION", "version")]:
            require(sum(m.name == "source/" + key for m in source.getmembers()) == 1, "Missing or duplicate source identity file")
            item = source.getmember("source/" + key)
            require(item.isfile() and item.size < 256, "Invalid source identity file")
            require(source.extractfile(item).read().decode().strip() == data[field], "Source identity differs: " + key)


def child(root, relative):
    path = root / relative
    require(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()), "Source path escapes bundle")
    return path


def put_blob(layout, content):
    digest = hashlib.sha256(content).hexdigest()
    path = layout / "blobs/sha256" / digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return "sha256:" + digest


def blob(layout, digest):
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "Invalid blob digest")
    path = child(layout, "blobs/sha256/" + digest[7:])
    require(path.is_file() and sha(path) == digest[7:], "Missing or altered source OCI blob")
    return path


def create(bundle, archive, revision, tree, version):
    name = Path(archive).name
    require(archive == name, "Source archive must be a basename")
    data = {"source_archive": name, "source_archive_sha256": sha(child(bundle, name)),
            "source_sha": revision, "source_tree": tree, "version": version,
            "source_oci_digest": "sha256:" + "0" * 64}
    # Validate identity before creating any output layout.
    require(re.fullmatch(r"[A-Za-z0-9._-]+_source\.tar\.gz", name), "Invalid source filename")
    require(re.fullmatch(r"[0-9a-f]{40}", revision) and re.fullmatch(r"[0-9a-f]{40}", tree), "Invalid source revision/tree")
    archive_check(child(bundle, name), data)
    layout = child(bundle, "source-oci")
    require(not layout.exists(), "Refusing to overwrite source OCI layout")
    layout.mkdir()
    config = b"{}"
    config_digest = put_blob(layout, config)
    layer = layout / "blobs/sha256" / data["source_archive_sha256"]
    shutil.copyfile(bundle / name, layer)
    manifest = {"schemaVersion": 2, "mediaType": MANIFEST_TYPE, "artifactType": TYPE,
                "config": {"mediaType": "application/vnd.oci.empty.v1+json", "digest": config_digest, "size": len(config)},
                "layers": [{"mediaType": "application/gzip", "digest": "sha256:" + data["source_archive_sha256"],
                            "size": layer.stat().st_size, "annotations": {"org.opencontainers.image.title": name}}],
                "annotations": {"org.opencontainers.image.revision": revision, "org.opencontainers.image.version": version}}
    raw = encoded(manifest)
    data["source_oci_digest"] = put_blob(layout, raw)
    (layout / "oci-layout").write_bytes(encoded({"imageLayoutVersion": "1.0.0"}))
    (layout / "index.json").write_bytes(encoded({"schemaVersion": 2, "manifests": [{"mediaType": MANIFEST_TYPE,
        "digest": data["source_oci_digest"], "size": len(raw)}]}))
    (bundle / "source-manifest.json").write_bytes(encoded(data))
    check(bundle, bundle / "source-manifest.json")
    return data


def check(bundle, manifest_path):
    data = metadata(manifest_path)
    archive_check(child(bundle, data["source_archive"]), data)
    layout = child(bundle, "source-oci")
    index = json.loads(child(layout, "index.json").read_text())
    require(len(index.get("manifests", [])) == 1 and index["manifests"][0]["digest"] == data["source_oci_digest"], "Source OCI index differs")
    raw = blob(layout, data["source_oci_digest"])
    require(index["manifests"][0]["size"] == raw.stat().st_size, "Source manifest size differs")
    manifest = json.loads(raw.read_text())
    require(manifest.get("artifactType") == TYPE and manifest.get("mediaType") == MANIFEST_TYPE, "Unexpected source artifact type")
    require(manifest.get("annotations", {}).get("org.opencontainers.image.revision") == data["source_sha"] and
            manifest.get("annotations", {}).get("org.opencontainers.image.version") == data["version"], "Source annotations differ")
    layers = manifest.get("layers", [])
    require(len(layers) == 1, "Expected one paired source archive")
    layer = layers[0]
    require(layer.get("mediaType") == "application/gzip" and layer.get("digest") == "sha256:" + data["source_archive_sha256"] and
            layer.get("annotations", {}).get("org.opencontainers.image.title") == data["source_archive"], "Source layer differs")
    require(blob(layout, layer["digest"]).stat().st_size == layer["size"], "Source layer size differs")
    blob(layout, manifest["config"]["digest"])
    return data


def repository(owner):
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]*", owner), "Invalid source repository owner")
    return "ghcr.io/" + owner + "/iacstack-controller"


def run_oras(arguments, env=None):
    return subprocess.run(["oras", *arguments], capture_output=True, env=env)


def verify(manifest_path, owner):
    data = metadata(manifest_path)
    reference = repository(owner) + "@" + data["source_oci_digest"]
    with tempfile.TemporaryDirectory(prefix="iacstack-source-read-") as directory:
        root = Path(directory)
        config = root / "registry.json"
        config.write_text('{"auths":{}}')
        env = {k: v for k, v in os.environ.items() if k not in ["GH_TOKEN", "GITHUB_TOKEN", "DOCKER_AUTH_CONFIG"]}
        env.update(ORAS_REGISTRY_CONFIG=str(config), DOCKER_CONFIG=str(root))
        args = ["--registry-config", str(config)]
        descriptor = run_oras(["manifest", "fetch", *args, "--descriptor", reference], env)
        require(descriptor.returncode == 0, "Corresponding Source is not anonymously accessible")
        require(json.loads(descriptor.stdout)["digest"] == data["source_oci_digest"], "Public source digest differs")
        result = run_oras(["pull", *args, "--output", str(root / "download"), reference], env)
        require(result.returncode == 0, "Anonymous paired-source download failed")
        archive_check(child(root / "download", data["source_archive"]), data)
    return {"reference": reference, "archive": data["source_archive"], "sha256": data["source_archive_sha256"]}


def copy_source(bundle, data, owner, options=(), env=None):
    ref = repository(owner) + ":source-" + data["version"]
    existing = run_oras(["manifest", "fetch", *options, "--descriptor", ref], env)
    if existing.returncode == 0:
        require(json.loads(existing.stdout)["digest"] == data["source_oci_digest"], "Source tag already points to different content")
    else:
        require(re.search(rb"MANIFEST_UNKNOWN|NAME_UNKNOWN|404\s*Not\s*Found|manifest unknown|name unknown|: not found", existing.stderr), "Cannot preflight source destination")
        # ORAS cp uses target-prefixed auth flags; manifest fetch is unary.
        copy_options = ["--to-registry-config" if item == "--registry-config" else item for item in options]
        copied = run_oras(["cp", "--from-oci-layout", str(bundle / "source-oci") + "@" + data["source_oci_digest"], *copy_options, ref], env)
        require(copied.returncode == 0, "Source publication failed")


def publish(bundle, manifest_path, owner, source_only=False):
    arguments = ["python3", "-B", str(ROOT / "scripts/check-license.py"), "--release"]
    if source_only:
        require(owner == "iacstack", "Scoped source publication uses only the existing public Controller repository")
        arguments += ["--source-only", "--bundle", str(bundle.resolve())]
    authorization = subprocess.run(arguments, cwd=ROOT, check=True, capture_output=True)
    scoped = json.loads(authorization.stdout) if source_only else None
    data = check(bundle, manifest_path)
    if source_only:
        require(scoped["status"] == "SOURCE_ONLY_AUTHORIZED" and scoped["scope"] == "SOURCE_OCI_ONLY",
                "No source-only publication authorization")
        for field, key in [("source_sha", "candidateSHA"), ("source_tree", "candidateTree"), ("version", "version"),
                           ("source_archive_sha256", "sourceArchiveSHA256"), ("source_oci_digest", "sourceOCIDigest")]:
            require(data[field] == scoped[key], "Source authorization differs before publication: " + field)
    if source_only:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        actor = os.environ.get("GITHUB_ACTOR")
        require(token and actor, "Source publication credentials are unavailable")
        with tempfile.TemporaryDirectory(prefix="iacstack-source-write-") as temporary:
            config = Path(temporary) / "registry.json"
            config.write_text('{"auths":{}}')
            config.chmod(0o600)
            env = dict(os.environ, ORAS_REGISTRY_CONFIG=str(config), DOCKER_CONFIG=temporary)
            login = subprocess.run(["oras", "login", "ghcr.io", "--registry-config", str(config),
                                    "--username", actor, "--password-stdin"], input=token.encode(),
                                   capture_output=True, env=env)
            require(login.returncode == 0, "Source publication login failed")
            copy_source(bundle, data, owner, ["--registry-config", str(config)], env)
        # The write credentials/config are already gone before anonymous read.
    else:
        copy_source(bundle, data, owner)
    # Source-only authorization never approves non-source artifacts. Availability
    # becomes a fact only after the actual credential-free content-bound read.
    result = verify(manifest_path, owner)
    if source_only:
        require(scoped["status"] == "SOURCE_ONLY_AUTHORIZED" and scoped["scope"] == "SOURCE_OCI_ONLY"
                and result["sha256"] == scoped["sourceArchiveSHA256"]
                and data["source_oci_digest"] == scoped["sourceOCIDigest"], "Source authorization/proof differs")
        proof = dict(scoped, schema=1, status="PASS", anonymousRead=True, reference=result["reference"], archive=result["archive"])
        target = bundle / "source-publication-proof.json"
        raw = encoded(proof)
        if target.exists() or target.is_symlink():
            require(not target.is_symlink() and target.read_bytes() == raw, "Refuse an altered/existing source proof")
        else:
            with target.open("xb") as destination:
                destination.write(raw)
        return proof
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "check", "verify", "publish"])
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--archive")
    parser.add_argument("--revision")
    parser.add_argument("--tree")
    parser.add_argument("--version")
    parser.add_argument("--owner")
    parser.add_argument("--source-only", action="store_true", help="Explicit fixed-v0.5 source-form authorization; never binary approval")
    args = parser.parse_args()
    try:
        require(not args.source_only or args.action == "publish", "Source-only scope is valid only for publication")
        if args.action == "create":
            result = create(args.bundle, args.archive, args.revision, args.tree, args.version)
        elif args.action == "check":
            result = check(args.bundle, args.manifest)
        elif args.action == "publish":
            result = publish(args.bundle, args.manifest, args.owner, args.source_only)
        else:
            result = verify(args.manifest, args.owner)
        print(json.dumps(result, sort_keys=True))
    except (SourceBlocked, KeyError, OSError, tarfile.TarError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit("SOURCE DISTRIBUTION BLOCKED: " + str(error)) from None


if __name__ == "__main__":
    main()

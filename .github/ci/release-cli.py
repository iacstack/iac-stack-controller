# SPDX-License-Identifier: Apache-2.0
"""Standalone operator assets inside the existing private release bundle."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

SUPPORTED = {f"{system}/{arch}" for system in ("linux", "darwin", "windows")
             for arch in ("amd64", "arm64")}
CHECKSUMS = "kubectl-iacstack-SHA256SUMS"


def platforms(scope):
    selected = scope.get("cliPlatforms")
    if (not isinstance(selected, list) or not selected or len(set(selected)) != len(selected)
            or not set(selected) <= SUPPORTED):
        raise ValueError("G1 must select a unique supported cliPlatforms list")
    return sorted(selected)


def filename(version, target):
    return f"kubectl-iacstack-{version}-{target.replace('/', '-')}.zip"


def checksum(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_nlink != 1:
        raise ValueError("Expected a regular standalone CLI file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_archive(folder, destination):
    # Only the executable, its build metadata and the target-specific legal
    # directory are materialized here. Never zip the workspace or release store.
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_symlink():
                raise ValueError("Linked file in plugin package")
            if path.is_file():
                archive.write(path, path.relative_to(folder).as_posix())


def package(candidate, bundle, scope, env):
    version = scope["version"]
    assets = bundle / "kubectl-plugin"
    assets.mkdir(mode=0o700)
    for target in platforms(scope):
        system, arch = target.split("/")
        build_env = dict(env, GOOS=system, GOARCH=arch, CGO_ENABLED="0", GOWORK="off", GOFLAGS="")
        with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
            folder = Path(temp)
            binary = folder / ("kubectl-iacstack.exe" if system == "windows" else "kubectl-iacstack")
            subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
                            "-ldflags", "-s -w -X main.version=" + version,
                            "-o", str(binary), "./cmd/iacstack"], cwd=candidate, env=build_env, check=True)
            subprocess.run(["bash", "scripts/collect-licenses.sh", str(folder / "legal"), "./cmd/iacstack"],
                           cwd=candidate, env=build_env, check=True)
            metadata = subprocess.check_output(["go", "version", "-m", str(binary)], cwd=candidate, env=build_env)
            # The first line contains the ephemeral host path.
            (folder / "go-build.txt").write_bytes(metadata.replace(os.fsencode(binary), binary.name.encode(), 1))
            provenance = dict(version=version, platform=target, source=scope["candidateSHA"],
                              tree=scope["candidateTree"], binarySHA256=checksum(binary),
                              run=env["GITHUB_RUN_ID"], attempt=env["GITHUB_RUN_ATTEMPT"])
            (folder / "provenance.json").write_text(json.dumps(provenance, sort_keys=True) + "\n")
            write_archive(folder, assets / filename(version, target))
    sums = "".join(f"{checksum(path)}  {path.name}\n" for path in sorted(assets.glob("*.zip")))
    (assets / CHECKSUMS).write_bytes(sums.encode())
    # Evaluation only. Keep this proposal private and outside the upload list.
    manifest = krew_manifest(scope, asset_hashes(bundle, scope))
    (bundle / "iacstack.yaml").write_text(json.dumps(manifest, indent=2) + "\n")


def asset_hashes(bundle, scope):
    folder = bundle / "kubectl-plugin"
    names = {filename(scope["version"], target) for target in platforms(scope)} | {CHECKSUMS}
    if (folder.resolve() != folder.absolute() or not folder.is_dir()
            or {p.name for p in folder.iterdir()} != names):
        raise ValueError("Unexpected CLI asset set")
    hashes = {name: checksum(folder / name) for name in sorted(names)}
    sums = "".join(f"{hashes[name]}  {name}\n" for name in sorted(names - {CHECKSUMS}))
    if (folder / CHECKSUMS).read_bytes() != sums.encode():
        raise ValueError("CLI checksum list differs")
    return hashes


def krew_manifest(scope, hashes):
    version = scope["version"]
    repo = "https://github.com/iacstack/iac-stack-controller"
    entries = []
    for target in platforms(scope):
        system, arch = target.split("/")
        name = filename(version, target)
        entries.append(dict(selector=dict(matchLabels=dict(os=system, arch=arch)),
                            uri=f"{repo}/releases/download/{version}/{name}", sha256=hashes[name],
                            bin="kubectl-iacstack.exe" if system == "windows" else "kubectl-iacstack"))
    return dict(apiVersion="krew.googlecontainertools.github.com/v1alpha2", kind="Plugin",
                metadata=dict(name="iacstack"), spec=dict(version=version, homepage=repo,
                shortDescription="Review and operate IaC stacks", platforms=entries))

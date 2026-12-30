# SPDX-License-Identifier: Apache-2.0
"""Standalone operator assets inside the existing private release bundle."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tempfile
import zipfile

SUPPORTED = {f"{system}/{arch}" for system in ("linux", "darwin", "windows")
             for arch in ("amd64", "arm64")}
CHECKSUMS = "kubectl-iacstack-SHA256SUMS"
KREW = "iacstack.yaml"
REQUIRED_NOTICES = {
    "legal/LICENSE", "legal/NOTICE", "legal/THIRD_PARTY_NOTICES.md",
    "legal/LICENSES/Apache-2.0.txt", "legal/third-party/go/LICENSE",
    "legal/toolchain.txt", "legal/go-modules.tsv",
}


def platforms(scope):
    selected = scope.get("cliPlatforms")
    if (not isinstance(selected, list) or not selected or not all(isinstance(t, str) for t in selected)
            or len(set(selected)) != len(selected)
            or not set(selected) <= SUPPORTED):
        raise ValueError("G1 must select a unique supported cliPlatforms list")
    return sorted(selected)


def filename(version, target):
    return f"kubectl-iacstack-{version}-{target.replace('/', '-')}.zip"


def executable(system):
    return "kubectl-iacstack.exe" if system == "windows" else "kubectl-iacstack"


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
                name = path.relative_to(folder).as_posix()
                entry = zipfile.ZipInfo.from_file(path, name)
                entry.create_system = 3  # Unix mode, including when testing on Windows.
                mode = 0o755 if name == executable("linux") else 0o644
                entry.external_attr = (stat.S_IFREG | mode) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                with path.open("rb") as src, archive.open(entry, "w") as dest:
                    shutil.copyfileobj(src, dest)


def compact_cli_notices(folder):
    """Deduplicate byte-identical Go dependency LICENSE files, retaining an
    attribution index. Never consolidate distinct text, NOTICE, source offers,
    uncertain project history, or files belonging to a different artifact."""
    legal = folder / "legal"
    seen = {}
    references = {}
    for path in sorted((legal / "third-party").rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected link in notice tree")
        if not path.is_file() or path.name != "LICENSE" or path.parent == legal / "third-party/go":
            continue
        key = checksum(path)
        name = path.relative_to(folder).as_posix()
        if key in seen and (folder / seen[key]).read_bytes() == path.read_bytes():
            references[name] = {"file": seen[key], "sha256": key}
            path.unlink()  # disposable staging copy only
        else:
            seen[key] = name
    if references:
        (legal / "license-index.json").write_text(json.dumps(references, sort_keys=True, indent=2) + "\n")
    return references


def verify_index(archive, names):
    index = "legal/license-index.json"
    if index not in names:
        return
    refs = json.loads(archive.read(index))
    if not isinstance(refs, dict) or not refs:
        raise ValueError("Invalid CLI license index")
    for old, ref in refs.items():
        target = ref["file"]
        if (old in names or target not in names or any(
                not p.startswith("legal/third-party/") or ".." in PurePosixPath(p).parts
                or not p.endswith("/LICENSE") for p in (old, target))
                or hashlib.sha256(archive.read(target)).hexdigest() != ref["sha256"]):
            raise ValueError("CLI license attribution differs")


def package(candidate, bundle, scope, env, *, collector=None):
    version = scope["version"]
    assets = bundle / "kubectl-plugin"
    assets.mkdir(mode=0o700)
    for target in platforms(scope):
        system, arch = target.split("/")
        build_env = dict(env, GOOS=system, GOARCH=arch, CGO_ENABLED="0", GOWORK="off", GOFLAGS="")
        with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
            folder = Path(temp)
            binary = folder / executable(system)
            subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
                            "-ldflags", "-s -w -X main.version=" + version,
                            "-o", str(binary), "./cmd/iacstack"], cwd=candidate, env=build_env, check=True)
            if collector is None:
                subprocess.run(["bash", "scripts/collect-licenses.sh", str(folder / "legal"), "./cmd/iacstack"],
                               cwd=candidate, env=build_env, check=True)
            else:
                collector(candidate, folder / "legal", build_env)
            references = compact_cli_notices(folder)
            metadata = subprocess.check_output(["go", "version", "-m", str(binary)], cwd=candidate, env=build_env)
            # The first line contains the ephemeral host path.
            (folder / "go-build.txt").write_bytes(metadata.replace(os.fsencode(binary), binary.name.encode(), 1))
            provenance = dict(version=version, platform=target, source=scope["candidateSHA"],
                              tree=scope["candidateTree"], binarySHA256=checksum(binary),
                              run=env["GITHUB_RUN_ID"], attempt=env["GITHUB_RUN_ATTEMPT"])
            if references:
                provenance["licenseIndexSHA256"] = checksum(folder / "legal/license-index.json")
            (folder / "provenance.json").write_text(json.dumps(provenance, sort_keys=True) + "\n")
            write_archive(folder, assets / filename(version, target))
            verify_archive(assets / filename(version, target), scope, target,
                           env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"])
    hashes = {path.name: checksum(path) for path in assets.glob("*.zip")}
    (assets / KREW).write_bytes(manifest_bytes(scope, hashes))
    hashes[KREW] = checksum(assets / KREW)
    (assets / CHECKSUMS).write_bytes(checksum_list(hashes))


def verify_archive(path, scope, target, run, attempt):
    """Inspect the actual ZIP without extracting or executing its contents."""
    system, arch = target.split("/")
    binary = executable(system)
    public = {binary, "go-build.txt", "provenance.json"}
    with zipfile.ZipFile(path) as archive:
        names = set()
        for member in archive.infolist():
            name = member.filename
            if (name in names or name != str(PurePosixPath(name))
                    or ".." in PurePosixPath(name).parts or "\\" in name or ":" in name
                    or not stat.S_ISREG(member.external_attr >> 16)
                    or not (name in public or name.startswith("legal/"))):
                raise ValueError("Unexpected file in plugin archive")
            names.add(name)
        if not (REQUIRED_NOTICES | public) <= names or any(
                not archive.getinfo(name).file_size for name in REQUIRED_NOTICES | public):
            raise ValueError("Incomplete plugin archive or notices")
        if system != "windows" and not (archive.getinfo(binary).external_attr >> 16) & stat.S_IXUSR:
            raise ValueError("Plugin is not executable")
        with archive.open(binary) as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        expected = dict(version=scope["version"], platform=target, source=scope["candidateSHA"],
                        tree=scope["candidateTree"], binarySHA256=digest, run=str(run), attempt=str(attempt))
        verify_index(archive, names)
        if "legal/license-index.json" in names:
            expected["licenseIndexSHA256"] = hashlib.sha256(archive.read("legal/license-index.json")).hexdigest()
        if json.loads(archive.read("provenance.json")) != expected:
            raise ValueError("Plugin binary or producer provenance differs")
        info = archive.read("go-build.txt").decode().splitlines()
        if not {"\tpath\tgithub.com/iacstack/iac-stack-controller/cmd/iacstack",
                "\tbuild\tGOOS=" + system, "\tbuild\tGOARCH=" + arch, "\tbuild\tCGO_ENABLED=0"} <= set(info):
            raise ValueError("Plugin build metadata differs from target")


def checksum_list(hashes):
    return "".join(f"{value}  {name}\n" for name, value in sorted(hashes.items())).encode()


def manifest_bytes(scope, hashes):
    # JSON is a YAML subset. Keep the exact same encoding across producer and verification.
    return (json.dumps(krew_manifest(scope, hashes), indent=2) + "\n").encode()


def asset_hashes(bundle, scope):
    folder = bundle / "kubectl-plugin"
    names = {filename(scope["version"], target) for target in platforms(scope)} | {KREW}
    if (folder.resolve() != folder.absolute() or not folder.is_dir()
            or {p.name for p in folder.iterdir()} != names | {CHECKSUMS}):
        raise ValueError("Unexpected CLI asset set")
    hashes = {name: checksum(folder / name) for name in sorted(names)}
    hashes_list = checksum(folder / CHECKSUMS)
    if (folder / CHECKSUMS).read_bytes() != checksum_list(hashes):
        raise ValueError("CLI checksum list differs")
    if (folder / KREW).read_bytes() != manifest_bytes(scope, hashes):
        raise ValueError("Krew manifest differs from selected archives")
    hashes[CHECKSUMS] = hashes_list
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
                            bin=executable(system)))
    return dict(apiVersion="krew.googlecontainertools.github.com/v1alpha2", kind="Plugin",
                metadata=dict(name="iacstack"), spec=dict(version=version, homepage=repo,
                shortDescription="Review and operate IaC stacks",
                description="Inspect IaC Stack Controller executions, review plans and submit approval decisions "
                            "using your current Kubernetes context and permissions.",
                platforms=entries))

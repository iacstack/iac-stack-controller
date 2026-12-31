#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reproduce kubectl legal evidence from pinned, local upstream inputs. Never run kubectl."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import zipfile

VERSION = "v1.36.8"
COMMIT = "1abd67dc4ffb0df7ceec088d2235ed34f0e2f398"
INDEX = "77966e0fd3e051675279e947dd669df39ed9875f46ca4a0320a99e0d20c5f7e3"
KUBE = "82fb67ec4ecba138357b456ac8ba0c3f5720dc50d3367a4a3a6c5a8a4ceb353a"
GO = "7ba849c2d7d0c485c79be44670a3693106e6c16adb373d8d50f92f5bd1003c01"
TOOLCHAIN = "go1.26.12"
REGISTRY = "registry.k8s.io/kubectl"
BINARIES = {
    "amd64": "ce77dd448bc306a1dee7b5913fa805b2dd1d6039340b8032b17be1b1c0c79f4d",
    "arm64": "3ad73beb978d0457a1f5368c79dd8bbc0b2205bce24ed74c7a14c305bb7b7beb",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def checked(path, digest):
    raw = path.read_bytes()
    require(sha(raw) == digest, "Upstream digest mismatch: " + path.name)
    return raw


def inspect(inputs, arch, index):
    desc, = [d for d in index["manifests"] if d["platform"]["os"] == "linux"
             and d["platform"]["architecture"] == arch]
    image = json.loads(checked(inputs / (arch + ".json"), desc["digest"][7:]))
    layer = image["layers"][-1]
    path = inputs / (arch + ".layer")
    checked(path, layer["digest"][7:])
    with tarfile.open(path) as archive:
        member, = [m for m in archive if m.name.removeprefix("./") == "bin/kubectl"]
        require(member.isfile(), "Missing regular kubectl")
        blob = archive.extractfile(member).read()
    binary = inputs / ("kubectl-" + arch)
    require(checked(binary, BINARIES[arch]) == blob, "Release and image differ")
    lines = subprocess.check_output(["go", "version", "-m", binary], text=True).splitlines()
    require(lines[0].endswith(": go1.26.11") and
            {"\tbuild\tGOOS=linux", "\tbuild\tGOARCH=" + arch, "\tbuild\tvcs.modified=false",
             "\tbuild\tvcs.revision=" + COMMIT, "\tpath\tk8s.io/kubernetes/cmd/kubectl"} <= set(lines),
            "Unexpected upstream Go build")
    built = inputs / ("rebuilt-" + arch)
    lines = subprocess.check_output(["go", "version", "-m", built], text=True).splitlines()
    require(lines[0].endswith(": " + TOOLCHAIN) and
            {"\tbuild\tGOOS=linux", "\tbuild\tGOARCH=" + arch, "\tbuild\tCGO_ENABLED=0",
             "\tpath\tk8s.io/kubernetes/cmd/kubectl"} <= set(lines), "Unexpected patched build")
    deps = [x.split("\t")[2:4] for x in lines if x.startswith("\tdep\t")]
    require(len(deps) == len(dict(deps)) == 80 and not any("\t=>\t" in x for x in lines),
            "Check kubectl modules and replacement sources")
    return dict(manifest=desc["digest"], layer=layer["digest"], upstreamSHA256=sha(blob),
                binarySHA256=sha(built.read_bytes()), bytes=built.stat().st_size,
                publishedChecksum=f"https://dl.k8s.io/release/{VERSION}/bin/linux/{arch}/kubectl.sha256"), dict(deps)


def inventory(inputs):
    index = json.loads(checked(inputs / "index.json", INDEX))
    platforms, modules = {}, {}
    for arch in BINARIES:
        platforms[arch], selected = inspect(inputs, arch, index)
        require(not modules or selected == modules, "Architecture-specific module set")
        modules = selected
    texts = {}
    sources = []
    for name, digest, url in [
        ("kubernetes.tar.gz", KUBE, "https://codeload.github.com/kubernetes/kubernetes/tar.gz/refs/tags/" + VERSION),
        ("go.src.tar.gz", GO, "https://dl.google.com/go/" + TOOLCHAIN + ".src.tar.gz"),
    ]:
        path = inputs / name
        sources.append(dict(url=url, sha256=digest, bytes=len(checked(path, digest))))
        with tarfile.open(path) as archive:
            for entry in archive:
                if not entry.isfile():
                    continue
                prefix, relative = entry.name.split("/", 1)
                if name == "go.src.tar.gz":
                    keep = (not relative.startswith("src/cmd/") and
                            PurePosixPath(relative).name in {"LICENSE", "PATENTS", "NOTICE", "COPYING"})
                else:
                    keep = ("/" not in relative or relative.startswith(("vendor/", "LICENSES/", "staging/src/"))) and (
                        re.match(r"(?i)^(licen[sc]e|copying|copyright|notice|patents|authors)", PurePosixPath(relative).name))
                if keep:
                    texts[prefix + "/" + relative] = archive.extractfile(entry).read()
    require("go/LICENSE" in texts and "go/PATENTS" in texts, "Missing Go terms")
    recipe = Path(__file__).with_name("build-kubectl.sh").read_bytes()
    overlays = {}
    for line in recipe.decode().split("<<'MODULES'\n")[1].split("\nMODULES")[0].splitlines():
        name, version, pin = line.split()
        require(modules.get(name) == version, "Unmatched patched module")
        archive = inputs / (pin + ".zip")
        sources.append(dict(url=f"https://proxy.golang.org/{name}/@v/{version}.zip",
                            sha256=pin, bytes=len(checked(archive, pin))))
        with zipfile.ZipFile(archive) as z:
            prefix = name + "@" + version + "/"
            overlays[name] = []
            for entry in z.namelist():
                if entry.startswith(prefix) and re.match(r"(?i)^(licen[sc]e|copying|copyright|notice|patents|authors)",
                                                         PurePosixPath(entry).name):
                    texts[entry] = z.read(entry)
                    overlays[name].append(entry)
    linked = []
    for name, version in sorted(modules.items()):
        paths = [n for n in texts if n.split("/", 1)[1].startswith(
            ("vendor/" + name + "/", "LICENSES/vendor/" + name + "/", "staging/src/" + name + "/"))]
        paths = overlays.get(name, paths)
        require(any(re.match("(?i)^(licen[sc]e|copying)", PurePosixPath(n).name) for n in paths),
                "Missing module terms: " + name)
        linked.append(dict(module=name, version=version, legalPaths=sorted(paths)))
    grouped = {}
    for path, data in sorted(texts.items()):
        grouped.setdefault(data, []).append(path)
    notice = bytearray(b"kubectl v1.36.8+iacstack.1, rebuilt with Go 1.26.12 and updated Go modules.\n"
                       b"Sources: see licensing/native/kubectl.json in the paired source archive.\n"
                       b"Each identical text follows its list of upstream paths. Includes bundled vendor notices.\n")
    for data, paths in grouped.items():
        notice.extend(("\n=== SHA256 " + sha(data) + "\n" + "\n".join(paths) + "\n===\n").encode())
        notice.extend(data + b"\n")
    return dict(schema=2, version=VERSION + "+iacstack.1", commit=COMMIT, toolchain=TOOLCHAIN,
                upstreamImage=REGISTRY + ":" + VERSION + "@sha256:" + INDEX, recipeSHA256=sha(recipe),
                platforms=platforms, modules=linked, sources=sources,
                legalFiles={p: sha(b) for p, b in sorted(texts.items())}, noticeSHA256=sha(notice)), notice


if __name__ == "__main__":
    data, notice = inventory(Path(sys.argv[1]))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "kubectl.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    (out / "kubectl-NOTICES.txt").write_bytes(notice)
    print(len(data["modules"]), "modules,", len(data["legalFiles"]), "legal paths,", data["noticeSHA256"])

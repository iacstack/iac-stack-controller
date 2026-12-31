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

VERSION = "v1.35.0"
COMMIT = "66452049f3d692768c39c797b21b793dce80314e"
INDEX = "0bb95b2a450875fc8ceaea2f9987a99fe27c228846e2e00b93b65ebb0d59034e"
KUBE = "ed32a4da18f41f8cde7d8484afafc76b6a008915425f69440228d8e63d3f420d"
GO = "22a5fd0a91efcd28a1b0537106b9959b2804b61f59c3758b51e8e5429c1a954f"
TOOLCHAIN = "go1.25.5"
REGISTRY = "registry.k8s.io/kubectl"
BINARIES = {
    "amd64": "a2e984a18a0c063279d692533031c1eff93a262afcc0afdc517375432d060989",
    "arm64": "58f82f9fe796c375c5c4b8439850b0f3f4d401a52434052f2df46035a8789e25",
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
    require(lines[0].endswith(": " + TOOLCHAIN) and
            {"\tbuild\tGOOS=linux", "\tbuild\tGOARCH=" + arch, "\tbuild\tvcs.modified=false",
             "\tbuild\tvcs.revision=" + COMMIT, "\tpath\tk8s.io/kubernetes/cmd/kubectl"} <= set(lines),
            "Unexpected upstream Go build")
    deps = [x.split("\t")[2:4] for x in lines if x.startswith("\tdep\t")]
    require(len(deps) == len(dict(deps)) == 80 and not any("\t=>\t" in x for x in lines),
            "Check kubectl modules and replacement sources")
    return dict(manifest=desc["digest"], layer=layer["digest"], binarySHA256=sha(blob),
                bytes=len(blob), publishedChecksum=f"https://dl.k8s.io/release/{VERSION}/bin/linux/{arch}/kubectl.sha256"), dict(deps)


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
    linked = []
    for name, version in sorted(modules.items()):
        paths = [n for n in texts if n.split("/", 1)[1].startswith(
            ("vendor/" + name + "/", "LICENSES/vendor/" + name + "/", "staging/src/" + name + "/"))]
        require(any(re.match("(?i)^(licen[sc]e|copying)", PurePosixPath(n).name) for n in paths),
                "Missing module terms: " + name)
        linked.append(dict(module=name, version=version, legalPaths=sorted(paths)))
    grouped = {}
    for path, data in sorted(texts.items()):
        grouped.setdefault(data, []).append(path)
    notice = bytearray(b"kubectl v1.35.0 and Go 1.25.5. Upstream license texts and attributions.\n"
                       b"Sources: see licensing/native/kubectl.json in the paired source archive.\n"
                       b"Each identical text follows its list of upstream paths. Includes bundled vendor notices.\n")
    for data, paths in grouped.items():
        notice.extend(("\n=== SHA256 " + sha(data) + "\n" + "\n".join(paths) + "\n===\n").encode())
        notice.extend(data + b"\n")
    return dict(schema=1, version=VERSION, commit=COMMIT, toolchain=TOOLCHAIN, image=REGISTRY + ":" + VERSION +
                "@sha256:" + INDEX, platforms=platforms, modules=linked, sources=sources,
                legalFiles={p: sha(b) for p, b in sorted(texts.items())}, noticeSHA256=sha(notice)), notice


if __name__ == "__main__":
    data, notice = inventory(Path(sys.argv[1]))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "kubectl.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    (out / "kubectl-NOTICES.txt").write_bytes(notice)
    print(len(data["modules"]), "modules,", len(data["legalFiles"]), "legal paths,", data["noticeSHA256"])

# SPDX-License-Identifier: Apache-2.0
"""Local review of one downloaded private draft. No builds or release credentials."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

if __name__ == "__main__":
    os.environ["VERSION"] = "v0.9.0"

import hosted_090 as h

d, g, k, proof, need = h.d, h.g, h.k, h.proof, h.need


def recover(downloads, packet):
    source, run = packet["source"], packet["producer"]
    pair = h.targets("linux")
    need(packet["phase"] == "linux" and set(packet["inputs"]) == set(pair) and re.fullmatch(r"[1-9][0-9]{0,18}", run)
         and set(packet["ids"]) == {h.bundle_name(key) for key in pair}, "Invalid native receipt set")
    os.environ.update(GITHUB_SHA=source["candidateSHA"], VERSION=h.VERSION)
    for key, target in pair.items():
        archive = downloads / h.bundle_name(key)
        need(0 < archive.stat().st_size <= h.MAX and g["sha"](archive) == packet["inputs"][key],
             "Changed native archive")
        h.unpack(archive, d.BASE / key, target, source)
    recovered = h.assemble(source, "linux", run, packet["inputs"], packet["draft"], packet["ids"])
    need(k.encode(recovered) == k.encode(packet), "Draft reconstruction differs")
    g["write"](d.BASE / h.PACKET, packet)
    g["write"](d.BASE / "acceptance-inputs.json", proof.inputs(packet))
    for name in ("cases", "acceptance-cli", "security"):
        (d.BASE / name).mkdir(mode=0o700)


def platform_layout(folder, packet, cpu, name, config):
    # Trivy may take the first runtime in a nested OCI index even with --platform.
    # Expose just the verified original descriptor, without copying or rewriting blobs.
    source = d.BASE / "bundle" / name
    digest = k.checksum(packet["manifest"]["digests"][name], "sha256:")
    blobs = source / "blobs/sha256"
    index = blobs / digest[7:]
    need(g["sha"](index) == digest[7:], "Changed image index")
    desc, = [x for x in g["read"](index)["manifests"]
             if x.get("platform", {}).get("os") == "linux"
             and x.get("platform", {}).get("architecture") == cpu]
    runtime = blobs / k.checksum(desc["digest"], "sha256:")[7:]
    need(g["sha"](runtime) == desc["digest"][7:] and runtime.stat().st_size == desc["size"]
         and g["read"](runtime)["config"]["digest"] == config, "Different scan runtime")
    view = folder / name
    view.mkdir(mode=0o700)
    (view / "blobs").symlink_to((source / "blobs").resolve(), target_is_directory=True)
    shutil.copyfile(source / "oci-layout", view / "oci-layout")
    g["write"](view / "index.json", dict(schemaVersion=2, manifests=[desc]))
    return view


def scans(packet, binary=None):
    results = {}
    private = d.BASE / "security"
    need(not private.is_symlink(), "Linked scan directory")
    for key, config in proof.image_configs(packet).items():
        cpu, name = key.split("/")
        path = private / (cpu + "-" + name + ".json")
        if binary:
            need(not path.exists() and not path.is_symlink(), "Existing private report")
            env = {x: os.environ[x] for x in ("PATH", "HOME", "TMPDIR") if x in os.environ}
            with tempfile.TemporaryDirectory(dir=private) as temp, (private / "trivy.log").open("ab") as log:
                view = platform_layout(Path(temp), packet, cpu, name, config)
                subprocess.run([str(binary), "image", "--input", str(view),
                                "--platform", "linux/" + cpu, "--scanners", "vuln", "--timeout", "10m",
                                "--ignorefile", os.devnull, "--list-all-pkgs",
                                "--format", "json", "--output", str(path)], check=True, env=env,
                               stdout=log, stderr=subprocess.STDOUT)
        raw = g["read"](path)
        if name != "controller":
            need(any(row.get("Target") == "usr/local/bin/kubectl" and row.get("Type") == "gobinary"
                     and row.get("Packages") for row in raw["Results"]), "Runner scan omitted kubectl")
        results[key] = dict(image=name, platform="linux/" + cpu, config=config,
                            digest=packet["manifest"]["digests"][name], reportSHA256=g["sha"](path),
                            **proof.summarize_scan(raw, config))
    return results


def scan(packet, archive):
    version, pinned = g["scanner_pin"](d.root)
    need(g["sha"](archive) == pinned, "Unexpected Trivy archive")
    with tempfile.TemporaryDirectory(dir=d.BASE) as tmp:
        binary = Path(tmp) / "trivy"
        with tarfile.open(archive, "r:gz") as source:
            item, = [m for m in source if m.name == "trivy"]
            need(item.isfile() and 0 < item.size < 200 * 1024**2, "Invalid scanner member")
            with source.extractfile(item) as src, binary.open("xb") as dest:
                shutil.copyfileobj(src, dest)
        binary.chmod(0o700)
        need(re.search(r"^Version:\s+" + re.escape(version) + r"$",
                       subprocess.check_output([str(binary), "--version"], text=True), re.M),
             "Scanner version differs")
        result = dict(binding=proof.binding(packet), scanner=dict(version=version, archiveSHA256=pinned),
                      scans=scans(packet, binary))
        g["write"](d.BASE / "scans.json", result)


def verify(packet):
    g["check_frozen_index"](d.BASE, packet["index"])
    need(g["sha"](d.BASE / "bundle/manifest.json") == proof.digest(packet["manifest"]), "Manifest drift")
    row = g["read"](d.BASE / "scans.json")
    need(row["scans"] == scans(packet), "Changed private scan reports")
    inputs = proof.inputs(packet)
    cases = proof.summarize_cases(d.BASE, packet, inputs)
    result = dict(**row, schema=1, inputsSHA256=proof.digest(inputs), cases=cases)
    proof.validate(result, packet)
    path = d.BASE / proof.FILE
    if not path.exists():
        g["write"](path, result)
    need(g["sha"](path) == proof.digest(result), "Stored summary differs")
    print(proof.FILE, proof.digest(result), "(technical evidence only, pending human review)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--review-sha256", required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--downloads", required=True, type=Path)
    prepare.add_argument("--trivy", required=True, type=Path)
    commands.add_parser("verify")
    args = parser.parse_args(argv)
    d.BASE = args.work.resolve()
    need(not d.BASE.is_relative_to(d.root) and not args.work.is_symlink(), "Use a private directory outside Git")
    review = (args.downloads if args.action == "prepare" else d.BASE) / h.PACKET
    packet = g["read"](review)
    need(g["sha"](review) == proof.digest(packet) == k.checksum(args.review_sha256)
         and packet["source"] == dict(g["source_id"](d.root), version=h.VERSION), "Wrong packet or checkout")
    if args.action == "prepare":
        d.BASE.mkdir(mode=0o700)
        recover(args.downloads, packet)
        scan(packet, args.trivy)
    else:
        verify(packet)


if __name__ == "__main__":
    os.umask(0o077)
    main()

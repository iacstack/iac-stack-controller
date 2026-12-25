"""Verify pinned v1 consumers or create a deterministic, uncompressed local tar."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile

LOCK = {"controller": "998e81bf152a6547951e86f1a42435c0e1dc8f71",
        "schema": "6df49588bd9ae062efb19240824623724956a86cbe63fd3b84d81100f73a0087",
        "manifest": "4c62eccfcdbca44203a382d88a0aa4dbacabc3c3e5b5434443d802139d753c8c"}


def bundle(root):
    data = {}
    def read(name, digest):
        path = root / name
        if name in data or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Invalid member")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("Member mismatch: " + name)
        data[name] = raw
        return json.loads(raw)
    read("manifest.schema.json", LOCK["schema"])
    cases = read("manifest.json", LOCK["manifest"])["cases"]
    if {r["case"] for r in cases} != {f"C{i:02}" for i in range(1,31)}:
        raise ValueError("Incomplete inventory")
    for row in cases:
        for key in ("input","expected"):
            read(row[key], row[key+"SHA256"])
    if {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} != set(data):
        raise ValueError("Unexpected inventory")
    return data


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--consumer", type=Path, action="append", default=[])
    parser.add_argument("--archive", type=Path)
    args=parser.parse_args()
    files=bundle(Path(__file__).with_name("v1"))
    for root in args.consumer:
        if json.loads((root/"lock.json").read_bytes()) != LOCK or bundle(root/"v1") != files:
            raise ValueError("Consumer mismatch")
    summary=dict(files=len(files), consumers=len(args.consumer), **LOCK)
    if args.archive:
        with tarfile.open(args.archive, "x:") as tar:
            for name,raw in sorted(files.items()):
                info=tarfile.TarInfo("v1/"+name)
                info.size=len(raw)
                tar.addfile(info, BytesIO(raw))
        summary["archiveSHA256"]=sha256(args.archive.read_bytes()).hexdigest()
    print(json.dumps(summary,sort_keys=True))


if __name__ == "__main__":
    main()

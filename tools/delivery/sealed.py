# SPDX-License-Identifier: Apache-2.0
"""Only reviewed, inventory-bound transport files enter encrypted custody."""
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

import custody as k


def recipient(value):
    k.need(re.fullmatch(r"age1[a-z0-9]{58}", value) is not None, "Missing custody recipient")
    return value


def seal(root, files, out, public):
    rows = [r for r in k.gate["inventory"](root) if r["path"].split("/")[0] in files]
    k.need(rows and not out.exists(), "Empty or existing transport")
    with subprocess.Popen(["age", "-r", recipient(public), "-o", str(out)], stdin=subprocess.PIPE) as proc:
        with proc.stdin, tarfile.open(fileobj=proc.stdin, mode="w|") as stream:
            for row in rows:
                stream.add(root / row["path"], arcname=row["path"], recursive=False)
        k.need(proc.wait() == 0, "Sealing failed")
    return k.gate["sha"](out)


def restore(encrypted, folder, identity, inventory_hash):
    # age authenticates every chunk and the final marker. Never consume a
    # partial plaintext, even when tar would accept its end marker.
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        archive = Path(tmp) / "transport.tar"
        with archive.open("xb") as dst:
            subprocess.run(["age", "-d", "-i", "-", str(encrypted)], input=identity.encode()+b"\n",
                           stdout=dst, stderr=subprocess.PIPE, check=True)
        folder.mkdir(mode=0o700)
        with tarfile.open(archive, mode="r:") as stream:
            for item in stream:
                path = PurePosixPath(item.name)
                k.need(item.isfile() and not path.is_absolute() and ".." not in path.parts and
                       str(path) == item.name and "\\" not in item.name, "Invalid transport member")
                dst = folder / path
                dst.parent.mkdir(parents=True, exist_ok=True)
                with stream.extractfile(item) as src, dst.open("xb") as out:
                    shutil.copyfileobj(src, out)
    k.need(k.digest(k.encode(k.gate["inventory"](folder))) == inventory_hash, "Transport changed")


def fetch(item, directory, label, digest):
    # Pin both the immutable Actions ZIP and the inner encrypted file.
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        raw = Path(tmp) / "artifact.zip"
        with raw.open("xb") as out:
            subprocess.run(["gh", "api", "repos/" + k.gate["REPO"] + "/actions/artifacts/" +
                            k.gate["run_id"](item["id"]) + "/zip"], stdout=out, stderr=subprocess.PIPE, check=True)
        k.need(raw.stat().st_size == item["size_in_bytes"] and
               "sha256:" + k.gate["sha"](raw) == item["digest"], "Changed artifact")
        dst = directory / (label + ".age")
        with zipfile.ZipFile(raw) as z:
            entry, = z.infolist()
            k.need(entry.filename == dst.name and entry.file_size <= raw.stat().st_size, "Unexpected envelope")
            with z.open(entry) as src, dst.open("xb") as out:
                shutil.copyfileobj(src, out)
        k.need(k.gate["sha"](dst) == digest, "Changed envelope")
        return dst

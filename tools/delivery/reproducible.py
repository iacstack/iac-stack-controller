# SPDX-License-Identifier: Apache-2.0
"""Canonicalize creation metadata before freezing a hosted native candidate."""
import gzip
from pathlib import PurePosixPath
import tarfile


def chart(raw, output):
    seen = set()
    with tarfile.open(raw, "r:gz") as src, output.open("xb") as file, \
            gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as dest:
        for entry in sorted(src, key=lambda e: e.name):
            name = PurePosixPath(entry.name)
            if (not entry.isfile() or entry.name in seen or ".." in name.parts or
                    not entry.name.startswith("iacstack-controller/") or str(name) != entry.name):
                raise ValueError("Unexpected chart entry")
            seen.add(entry.name)
            stable = tarfile.TarInfo(entry.name)
            stable.size, stable.mode = entry.size, entry.mode
            dest.addfile(stable, src.extractfile(entry))
    if "iacstack-controller/Chart.yaml" not in seen:
        raise ValueError("Missing chart metadata")

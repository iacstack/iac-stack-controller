# SPDX-License-Identifier: Apache-2.0
"""Compare installed Python wheel licenses to the reviewed native inventory."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys

arch = {"aarch64": "arm64", "x86_64": "amd64"}[platform.machine()]
for path, digest in (
    (Path(sys.base_prefix) / "lib/python3.12/LICENSE.txt", "3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf"),
    (importlib.metadata.distribution("pip").locate_file("pip-25.0.1.dist-info/LICENSE.txt"),
     "634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104"),
):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Interpreter or pip license mismatch")
entries = json.loads(Path(sys.argv[1]).read_bytes())
for entry in entries:
    dist = importlib.metadata.distribution(entry["name"])
    wheel = entry["wheels"][arch]
    if dist.version != entry["version"]:
        raise ValueError("Unexpected " + entry["name"] + " version")
    files = wheel["notices"]
    if not files:
        if entry["name"] != "lockfile":
            raise ValueError("No license for " + entry["name"])
        files = {"/usr/share/licenses/iacstack/LICENSES/lockfile-0.12.2.txt": "a26276d53dacb369641f31aa0fe37216028a0d93753f862ae206ce04f54b7b29"}
    for name, expected in files.items():
        if hashlib.sha256(dist.locate_file(name).read_bytes()).hexdigest() != expected:
            raise ValueError("License mismatch for " + name)
print("PASS", len(entries), "Python dependencies and notices on", arch)

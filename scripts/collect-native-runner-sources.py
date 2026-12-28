#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Copy the exact runner application sources for private distribution review.

Debian packages are separate parts of image acceptance.
This collector cannot grant distribution approval.
"""
import argparse
import json
from pathlib import Path
import runpy
import tempfile
from urllib.parse import urlsplit

tools = runpy.run_path(str(Path(__file__).with_name("collect-upstream-sources.py")))
require = tools["require"]
ROOT = Path(__file__).resolve().parents[1] / "licensing/native"


def inputs(root):
    sizes = json.loads((root / "archive-sizes.json").read_bytes())
    files = {}

    def add(key, url, size, target, platform):
        record = files.setdefault(key, dict(sha256=key, url=url, bytes=size, targets=[], platforms=[],
                                            path="archives/" + key + "/" + urlsplit(url).path.split("/")[-1]))
        require(record["url"] == url and record["bytes"] == size, "Inconsistent archive identity")
        for field, value in (("targets", target), ("platforms", platform)):
            if value not in record[field]:
                record[field].append(value)

    for arch in ("amd64", "arm64"):
        platform = "linux/" + arch
        for engine, version in (("terraform", "1.17.3"), ("opentofu", "1.13.13")):
            data = json.loads((root / f"{engine}-{version}-linux-{arch}.json").read_bytes())
            require(data["engine"] == engine and data["engineVersion"] == version
                    and data["platform"] == platform and not data["errors"]
                    and not data["unresolvedLocalModules"], "Unexpected engine inventory")
            source = data["engineSource"]
            key = source["sha256"]
            add(key, source["sourceURL"], sizes[key], "runner-" + engine, platform)
            for module in data["modules"]:
                if module["sourceKind"] == "engine-source-archive":
                    require(module["sourceArchiveSHA256"] == source["sha256"], "Local module mismatch")
                else:
                    key = module["archiveSHA256"]
                    add(key, module["sourceURL"], sizes[key], "runner-" + engine, platform)
    require(files.keys() == sizes.keys(), "Incomplete engine source inventory")
    requirements = (root / "ansible.lock").read_text().splitlines()
    python = json.loads((root / "python.json").read_bytes())
    require(len(requirements) == len(python) > 0, "Incomplete Python inventory")
    for entry, line in zip(python, requirements):
        wheels = entry["wheels"]
        require(set(wheels) == {"amd64", "arm64"} and line.split()[0] == entry["name"] + "==" + entry["version"]
                and set(line.split()[1:]) == {"--hash=sha256:" + w["sha256"] for w in wheels.values()},
                "Python lock differs from wheel inventory")
        source = entry["source"]
        for arch in wheels:
            add(source["sha256"], source["url"], source["bytes"], "runner-ansible", "linux/" + arch)
    runtime = json.loads((root / "python-runtime.json").read_bytes())
    require(set(runtime["manifests"]) == {"amd64", "arm64"}
            and runtime["imageDigest"] in (root.parents[1] / "Dockerfile").read_text(),
            "Python image differs from the inventory")
    for source in runtime["sources"]:
        for arch in runtime["manifests"]:
            add(source["sha256"], source["url"], source["bytes"], "runner-ansible", "linux/" + arch)
    return dict(schema=2, project="iac-stack-controller", platform="linux/amd64,linux/arm64",
                files=[files[k] for k in sorted(files)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "index.json"
        path.write_text(json.dumps(inputs(ROOT), indent=2, sort_keys=True) + "\n")
        print(tools["collect"](path, args.output, args.cache, args.fetch, native=True))

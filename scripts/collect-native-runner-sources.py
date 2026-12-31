#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Copy the exact runner application sources for private distribution review.

Debian packages are separate parts of image acceptance.
This collector cannot grant distribution approval.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
from urllib.parse import urlsplit

tools = runpy.run_path(str(Path(__file__).with_name("collect-upstream-sources.py")))
require = tools["require"]
ROOT = Path(__file__).resolve().parents[1] / "licensing/native"


def inputs(root, *, kubectl_sources=()):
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
    for source in kubectl_sources:
        for target in ("runner-terraform", "runner-opentofu", "runner-ansible"):
            for arch in ("amd64", "arm64"):
                add(source["sha256"], source["url"], source["bytes"], target, "linux/" + arch)
    return dict(schema=2, project="iac-stack-controller", platform="linux/amd64,linux/arm64",
                files=[files[k] for k in sorted(files)])



def delivery_index(root):
    """Attach Debian sources and exact package expectations to the reviewed app sources."""
    kubectl = json.loads((root / "kubectl.json").read_bytes())
    recipe = root.parents[1] / "scripts/build-kubectl.sh"
    dockerfile = (root.parents[1] / "Dockerfile").read_text()
    require(hashlib.sha256(recipe.read_bytes()).hexdigest() == kubectl["recipeSHA256"] and
            all(p["binarySHA256"] in dockerfile for p in kubectl["platforms"].values()) and
            hashlib.sha256((root / "kubectl-NOTICES.txt").read_bytes()).hexdigest() ==
            kubectl["noticeSHA256"], "kubectl source or notices differ")
    data = inputs(root, kubectl_sources=kubectl["sources"])
    system = json.loads((root / "systems.json").read_bytes())
    baseline = json.loads((root.parent / "upstream-source-index.json").read_bytes())
    data["goRuntimeNotices"] = baseline["goRuntimeNotices"]
    images = ("controller", "runner-terraform", "runner-opentofu", "runner-ansible")
    arches = ("amd64", "arm64")
    expected = {arch + "/" + image for arch in arches for image in images}
    require(set(system["packages"]) == expected, "Missing native OS inventory")
    data["expectedArtifacts"] = system["packages"]
    required = {}
    for key, packages in system["packages"].items():
        arch, image = key.split("/")
        require(packages and len({row["package"] for row in packages}) == len(packages), "Duplicate packages")
        for row in packages:
            require(row["architecture"] in (arch, "all"), "Wrong package architecture")
            for source in [row, *row["builtUsing"], *row["staticBuiltUsing"]]:
                pair = (source["sourcePackage"], source["sourceVersion"])
                required.setdefault(pair, set()).add(key)
    files = {row["path"]: row for row in baseline["files"] if row["kind"] == "debian-source-file"}
    components = {(x["sourcePackage"], x["sourceVersion"]): x for x in baseline["components"]
                  if x["id"].startswith("debian:")}
    for row in system["files"]:
        require(row["path"] not in files and row["kind"] == "debian-source-file", "Overlapping source pin")
        files[row["path"]] = row
    for item in system["components"]:
        pair = item["sourcePackage"], item["sourceVersion"]
        require(pair in required and pair not in components, "Unexpected OS source pin")
        components[pair] = item
    data["components"] = []
    used = set()
    for pair, keys in sorted(required.items()):
        item = components[pair]
        targets = sorted({key.split("/")[1] for key in keys})
        platforms = sorted({"linux/" + key.split("/")[0] for key in keys})
        require(item["id"] == "debian:" + pair[0] + "@" + pair[1] and
                sum(path.endswith(".dsc") for path in item["sourceFiles"]) == 1, "Missing descriptor")
        data["components"].append(dict(item, targets=targets, platforms=platforms))
        for name in item["sourceFiles"]:
            require(name not in used and name.rsplit("/", 1)[0] == item["directory"], "OS source alias")
            used.add(name)
            data["files"].append(dict(files[name], targets=targets, platforms=platforms))
    require(all(r["path"] in used for r in system["files"]), "Unused source file")
    return data


def serialized(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--include-system", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "index.json"
        path.write_bytes(serialized(delivery_index(ROOT) if args.include_system else inputs(ROOT)))
        print(tools["collect"](path, args.output, args.cache, args.fetch, native=True))

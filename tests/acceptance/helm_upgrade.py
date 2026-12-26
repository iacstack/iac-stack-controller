#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline development check. No package, Kubernetes API, upgrade receipt or G2 evidence."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CHART = "charts/iacstack-controller"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def source_chart(version, folder):
    # The released source may be a pre-squash commit. Never substitute current main.
    if not re.fullmatch(r"v\d+\.\d+\.\d+", version):
        raise ValueError("Supply the exact published baseline")
    record, = (ROOT / "licensing/artifact-reviews").glob(version + "-*.json")
    review = json.loads(record.read_bytes())
    ref = review["candidateSHA"]
    assert review["gate"] == "G2" and review["status"] == "approved" and review["version"] == version
    assert re.fullmatch(r"[a-f0-9]{40}", ref)
    assert git("rev-parse", ref + "^{tree}").decode().strip() == review["candidateTree"]
    for path in git("ls-tree", "-r", "--name-only", ref, CHART).decode().splitlines():
        dest = folder / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(git("show", ref + ":" + path))
    chart = folder / CHART
    assert yaml.safe_load((chart / "Chart.yaml").read_bytes())["appVersion"] == version
    return chart, ref


def render(helm, path, values, upgrade=False):
    args = [helm, "template", "controller", str(path), "--namespace", "platform-system",
            "--include-crds", "--values", "-"]
    if upgrade:
        args.append("--is-upgrade")
    data = subprocess.check_output(args, input=json.dumps(values).encode())
    objects = {}
    for doc in yaml.safe_load_all(data):
        if not doc:
            continue
        meta = doc["metadata"]
        key = (doc["kind"], meta.get("namespace", ""), meta["name"])
        assert key not in objects, key
        objects[key] = doc
    return objects


def compatibility(old, new):
    # Formatting alone can rotate the content-addressed ConfigMap. Validate
    # the mounted name and the actual parsed configuration on both sides.
    def config(objects):
        key, = (key for key in objects if key[0] == "ConfigMap")
        item = objects.pop(key)
        pod = objects["Deployment", "platform-system", "controller"]["spec"]["template"]["spec"]
        assert item["immutable"] is True
        assert any(v.get("configMap", {}).get("name") == key[2] for v in pod["volumes"])
        return yaml.safe_load(item["data"]["controller-config.yaml"])

    assert config(old) == config(new)
    assert old.keys() == new.keys(), old.keys() ^ new.keys()
    for key, doc in old.items():
        current = new[key]
        if key[0] == "Deployment":
            assert doc["spec"]["selector"] == current["spec"]["selector"]
            assert doc["spec"]["template"]["spec"]["serviceAccountName"] == current["spec"]["template"]["spec"]["serviceAccountName"]
        elif key[0] != "CustomResourceDefinition":
            # Includes Service identity, roles and bindings for existing aliases.
            assert doc == current, key


def check_crds(old, new):
    docs = {key[2]: doc for key, doc in new.items() if key[0] == "CustomResourceDefinition"}
    chart = ROOT / CHART / "crds"
    files = {path.name for path in chart.glob("*.yaml")}
    assert files == {path.name for path in (ROOT / "config/crd").glob("*.yaml")}
    assert len(files) == len(docs) == 7  # The complete published v0.6.0 inventory.
    for path in chart.glob("*.yaml"):
        assert path.read_bytes() == (ROOT / "config/crd" / path.name).read_bytes()
        obj = yaml.safe_load(path.read_bytes())
        assert docs[obj["metadata"]["name"]] == obj
    # v0.6.0 objects omit both of these optional fields. Strip just these changes
    # and require the previous API, storage flags and validation rules verbatim.
    stack = docs["iacstacks.iacstack.io"]
    props = stack["spec"]["versions"][0]["schema"]["openAPIV3Schema"]["properties"]
    reconciliation = props["spec"]["properties"]["reconciliation"]
    mode = reconciliation["properties"].pop("driftCheckMode")
    assert mode["enum"] == ["Reconcile", "ReadOnly"] and "default" not in mode
    assert props["status"]["properties"].pop("lastScheduledCheckTime")["format"] == "date-time"
    guard = " && !has(self.driftCheckMode)"
    assert any(guard in item["rule"] for item in reconciliation["x-kubernetes-validations"])
    for rule in reconciliation["x-kubernetes-validations"]:
        rule["rule"] = rule["rule"].replace(guard, "")
    for name, doc in docs.items():
        assert old["CustomResourceDefinition", "", name] == doc, name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helm", default="helm")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Python assertions are required")
    with tempfile.TemporaryDirectory() as temp:
        old, ref = source_chart("v0.6.0", Path(temp))
        current = ROOT / CHART
        prior = yaml.safe_load((old / "values.yaml").read_bytes())
        aliases = prior["workflows"]
        tekton = dict(name="tekton", namespace="tekton-lab", engine="tekton",
                      pipelineRef=dict(name="iacstack", sha256="a" * 64), serviceAccountName="runner")
        for label, values in (
            ("default-argo", prior),
            ("namespaced-argo", {"controller": {"watchAllNamespaces": False}}),
            ("tekton", {"workflows": [tekton]}),
            ("mixed", {"workflows": aliases + [tekton], "defaultWorkflow": aliases[0]["name"]}),
        ):
            before = render(args.helm, old, values)
            upgraded = render(args.helm, current, values, upgrade=True)
            compatibility(before, upgraded)
            if label == "default-argo":
                check_crds(before, upgraded)
            print("PASS source render", label, ref, "->", current.name, "(7 CRDs)")
        print("No cluster, packaged bytes, runtime migration or rollback tested.")


if __name__ == "__main__":
    main()

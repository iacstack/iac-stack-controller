"""Provider-free plans and published Gate. Substitute Git transport and review storage."""
import base64
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "examples/orchestration/v1/workflow"
sys.path.insert(0, str(KIT))
import runner


def exercise(tool, engine, directory, gate):
    bundle = directory / "bundle"
    args = ["iacstack", "generate", "workflow", "--preset", "policy-gate",
            "--engine", engine, "--tool", tool, "--output", bundle]
    subprocess.run(args, check=True)
    spec = yaml.safe_load((bundle / "workflow.yaml").read_bytes())["spec"]
    if engine == "argo":
        container = spec["templates"][0]["container"]
    else:
        container = spec["tasks"][0]["taskSpec"]["steps"][0]
    cfg = json.loads(next(e["value"] for e in container["env"] if e["name"] == "RECIPE"))
    sample = yaml.safe_load((bundle / "examples/stack.example.yaml").read_bytes())["spec"]
    intent = dict(stack="example", namespace="local", uid="test", generation=1,
                  operation="apply", revisionAnnotation="", deleting=False,
                  inputs=sample["inputs"], sourceRef=sample["sourceRef"])
    h = runner.fingerprint(intent)
    req = dict(workflow="example-" + h[:16] + "-1", intentHash=h, intent=intent)
    env = dict(INTENT=json.dumps(req), WORKFLOW=req["workflow"],
               IACSTACK_WORKFLOW_UID="run-1", HOME=str(directory), PATH=os.environ["PATH"])
    out, results = directory / "outputs", directory / "results"
    for p in (out, results, directory / "work", directory / "state"):
        p.mkdir()

    def checkout(ref, role):
        if role == "module":
            dst = directory / "module"
            shutil.copytree(KIT / "module", dst / sample["sourceRef"]["path"])
            return dst
        assert role == "policy" and ref == cfg["policy"]
        return gate

    def local(path):
        if path == "/tekton/results":
            return results
        return out / Path(path).relative_to("/tmp")

    def cli(*args):
        if args[:2] == ("authorization", "claim"):
            raise AssertionError("Unexpected claim")
        args = [str(out / "review.txt") if a == "/tmp/review.txt" else a for a in args]
        return runner.call("iacstack", "--output-dir", out, *args)[0]

    original = runner.call
    stored = []

    def call(*args, **kwargs):
        if args[0] == "kubectl":
            assert engine == "tekton" and args[1] == "create" and not stored
            receipt = json.loads(kwargs["payload"])
            assert receipt["immutable"] is True
            stored.append(base64.b64decode(receipt["data"]["plan"]))
            return b"fixture-review-uid", 0
        if args[0] not in ("iacstack", "terraform", "tofu") or args[1] == "apply":
            raise AssertionError("Unexpected runtime operation")
        return original(*args, **kwargs)

    def run(phase):
        runner.run(cfg, phase, checkout, directory / "work", directory / "state", out, results)

    with patch.dict(os.environ, env, clear=True), patch.object(runner, "cli", cli), \
            patch.object(runner, "Path", local), patch.object(runner, "call", call):
        run("plan")
        if engine == "argo":
            assert (out / "route").read_text() == "RequireApproval"
            token = (out / "plan-id").read_text()
            os.environ["PLAN_ID"] = token
            run("review")
        else:
            signal = json.loads((results / "signal").read_bytes())
            assert signal["decision"] == (results / "decision").read_text() == "RequireApproval"
            token = (results / "plan-id").read_text()
            assert token == signal["planID"]
            assert stored == [(out / "review.txt").read_bytes()]
            assert signal["reviewDigest"] == signal["approval"]["preview"]["sha256"]
        envelope = json.loads((out / "iacstack-approval-request").read_bytes())
        assert envelope["planID"] == token
        assert envelope["preview"]["sha256"] == runner.sha256((out / "review.txt").read_bytes()).hexdigest()
        assert not (out / "authorization-request").exists()
        assert not (out / "execution-result").exists()
        print(tool, engine, "offline plan + gate + review PASS, no claim")


if __name__ == "__main__":
    fixtures = Path(os.environ["GATE_FIXTURES"]).resolve(strict=True)
    for tool, engine in product(("terraform", "opentofu"), ("argo", "tekton")):
        with tempfile.TemporaryDirectory() as folder:
            exercise(tool, engine, Path(folder), fixtures)

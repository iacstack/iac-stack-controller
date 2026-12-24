import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cycle", ROOT / ".github/ci/release-cycle.py")
cycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)


class ProducerTests(unittest.TestCase):
    def test_only_successful_build_of_the_selected_version_and_attempt(self):
        producer = dict(version="v1.2.3", producerRunID=11, producerAttempt=1, controlPlaneSHA="a"*40)
        repo = dict(full_name=cycle.g["REPO"])
        run = dict(id=11, path=cycle.WORKFLOW, event="workflow_dispatch", repository=repo, head_repository=repo,
                   head_sha="a"*40, head_branch="main", status="completed", conclusion="success")
        jobs = {"jobs": [dict(name="Private release / stage", conclusion="success")]}
        def api(path):
            return run if path == "actions/runs/11" else jobs
        with patch.dict(cycle.g, read=lambda _: producer, gh=api):
            cycle.verify_producer(ROOT, "v1.2.3")
            jobs["jobs"][0]["conclusion"] = "skipped"
            with self.assertRaises(ValueError):
                cycle.verify_producer(ROOT, "v1.2.3")
            run["head_branch"] = "fork"
            with self.assertRaises(ValueError):
                cycle.verify_producer(ROOT, "v1.2.3")

    def test_cloud_scope_requires_explicit_review(self):
        import runpy
        fixture = runpy.run_path(str(ROOT / "tests/release/test_release_gate.py"))
        gate = fixture["g"]
        scope = fixture["fixture"]()[0]
        scope["qualification"] = [r for r in scope["qualification"] if r["environment"] == "Kind"]
        with self.assertRaises(ValueError):
            gate.scope_check(scope, fixture["V"], fixture["S"])
        scope["cloudScope"] = dict(decision="out-of-scope", reason="Docs and toolchain only",
                                   providerInputsChanged=False)
        gate.scope_check(scope, fixture["V"], fixture["S"])
        scope["cloudScope"]["providerInputsChanged"] = True
        with self.assertRaises(ValueError):
            gate.scope_check(scope, fixture["V"], fixture["S"])

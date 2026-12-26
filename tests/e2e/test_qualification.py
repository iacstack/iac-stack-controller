"""Prove each opt-in profile supplements the shared matrix and fails closed."""

import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import qualification as q  # noqa: E402
import continuous  # noqa: E402
from adoption.typed.smoke import CASES as TYPED_CASES  # noqa: E402
from run import SCENARIOS  # noqa: E402


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.safe_load((q.ROOT / ".github/workflows/iacstack-kind-e2e.yml").read_text())

    def test_no_overlapping_argo_profiles(self):
        expression = self.workflow["jobs"]["kind-e2e"]["strategy"]["matrix"]
        selected = max((json.loads(raw)["include"] for raw in re.findall(r"'(\{[^']+\})'", expression)), key=len)
        for tool in ("terraform", "tofu"):
            cases = [case for item in selected if item["engine"] == tool for case in item["scenarios"].split()]
            self.assertEqual(len(cases), len(set(cases)))
            self.assertEqual(set(SCENARIOS) - set(cases), set(q.ARGO))
            self.assertFalse(set(cases) & set(q.ARGO))

    def test_continuous_case_manifest(self):
        source = (HERE / "continuous.py").read_text()
        compile(source, "continuous.py", "exec")
        cases = re.findall(r'with checkpoint\("([a-z-]+)"\)', source)
        self.assertCountEqual(q.required("continuous"), cases)
        self.assertIn("partial", cases)
        self.assertIn("direct-drift", cases)
        self.assertEqual(q.plan("continuous", Path("tmp"))[:2], ("argo", "terraform"))

    def test_continuous_waits_only_for_the_requested_claim(self):
        lab = Mock()
        lab.wait.side_effect = lambda message, read: read()
        ticket = {"uid": "request"}
        run = {"runRequest": ticket, "workflow": "current", "intentHash": "expected"}
        claim = {"workflow": "current", "intentHash": "expected"}
        status = {"execution": {"finishedAt": "previous"}, "claim": claim}
        lab.stack.return_value = {"status": status}
        self.assertIsNone(continuous.wait_claim(lab, ticket))
        status["execution"] = run
        self.assertEqual(continuous.wait_claim(lab, ticket), run)
        status["claim"] = dict(claim, workflow="other")
        with self.assertRaises(AssertionError):
            continuous.wait_claim(lab, ticket)
        del status["claim"]
        self.assertIsNone(continuous.wait_claim(lab, ticket))
        for end in ("finishedAt", "observationEndedAt"):
            status["execution"] = {**run, end: "now"}
            with self.assertRaisesRegex(AssertionError, "ended before claim"):
                continuous.wait_claim(lab, ticket)

    def test_dispatch_requires_explicit_success(self):
        jobs = self.workflow["jobs"]
        events = self.workflow.get("on", self.workflow.get(True))
        profiles = events["workflow_dispatch"]["inputs"]["profile"]["options"]
        self.assertEqual(profiles[0], "full")
        self.assertEqual(set(profiles) - {"full", "terraform-v040"}, set(q.PROFILES))
        self.assertIn("github.event_name == 'workflow_dispatch'", jobs["additional"]["if"])
        self.assertFalse(any("actions/upload" in s.get("uses", "") for s in jobs["additional"]["steps"]))
        gate = jobs["gate"]["steps"][0]["run"]
        for profile in q.PROFILES:
            self.assertIn(profile, jobs["additional"]["if"])
            self.assertNotIn(profile, jobs["kind-e2e"]["if"])
            driver, tool, cmd = q.plan(profile, Path("/tmp/test"))
            self.assertNotIn("benchmark", cmd)
            if driver == "tekton":
                self.assertIn(tool, cmd)
                self.assertTrue(set(SCENARIOS) <= q.required(profile))
            if sys.platform == "linux":
                for status in ("skipped", "failure", "success"):
                    env = dict(PROFILE=profile, MATRIX_RESULT="skipped", ADDITIONAL_RESULT=status, EVIDENCE="success")
                    result = subprocess.run(["bash", "-e", "-c", gate], env=env)
                    self.assertEqual(result.returncode == 0, status == "success")
        with self.assertRaises(ValueError):
            q.plan("unknown", Path("/tmp/test"))

    def test_targeted_tekton_is_distinct_from_full_profile(self):
        for profile in ("tekton-terraform", "tekton-tofu"):
            self.assertEqual(q.selection(profile, ""), [])
            self.assertEqual(q.required(profile), set(q.inventory("tekton", [])) | {"setup", "cleanup"})
            for raw in ("  ", "unknown", "setup", "cleanup", "governed --output"):
                with self.assertRaises(ValueError):
                    q.selection(profile, raw)
            cases = q.selection(profile, "window governed governed")
            cmd = q.plan(profile, Path("/tmp/output"), cases)[2]
            self.assertEqual(cmd[-4:], ["--scenario", "governed", "--scenario", "window"])
            self.assertEqual(q.required(profile, cases), {"setup", "governed", "impact", "window", "cleanup"})
            self.assertEqual(q.required(profile, q.selection(profile, "helm-uninstall")),
                             {"setup", "quickstart", "helm-uninstall", "cleanup"})
        with self.assertRaises(ValueError):
            q.selection("argo-contracts", "governed")

    def test_typed_inputs_are_dispatch_only_and_require_native_pairs(self):
        args = ("typed-inputs", "mixed", "both")
        self.assertEqual(q.plan(args[0], Path("tmp")), (*args[1:], ["bash", "tests/e2e/adoption/typed/qualify.sh"]))
        with self.assertRaises(ValueError):
            q.selection(args[0], "governed")
        validate = self.workflow["jobs"]["evidence"]["steps"][-1]["run"]
        self.assertIn(args[0], validate)
        if sys.platform == "linux":
            for event, targeted, reuse, valid in (("workflow_dispatch", "", "", True),
                                                  ("workflow_dispatch", "window", "", False),
                                                  ("workflow_dispatch", "", "123", False),
                                                  ("schedule", "", "", False)):
                env = dict(PROFILE=args[0], TEKTON_CASES=targeted, REUSE_RUN_ID=reuse, GITHUB_EVENT_NAME=event)
                self.assertEqual(subprocess.run(["bash", "-e", "-c", validate], env=env).returncode == 0, valid)
        line = "PASS case=typed-values engine=tekton binary=tofu child=TaskRun check=plan"
        self.assertEqual(q.marker(line, *args), line)
        for src, bad in (("tekton", "argo"), ("tofu", "terraform"), ("TaskRun", "Workflow"),
                         ("plan", "payload"), ("typed-values", "unrelated")):
            self.assertIsNone(q.marker(line.replace(src, bad), *args))

    def test_typed_gate_rejects_duplicate_engine_missing_cleanup_or_failure(self):
        def markers(engine, tool, child):
            return [f"PASS case=typed-{case} engine={engine} binary={tool} child={child} check=plan"
                    for case in TYPED_CASES]

        argo = markers("argo", "terraform", "Workflow")
        tekton = markers("tekton", "tofu", "TaskRun")
        setup = "PASS case=setup engine=mixed binary=both child=none check=both_ready"
        cleanup = "PASS case=cleanup engine=mixed binary=both child=none check=lab_removed"
        complete = [setup, *argo, *tekton, cleanup]
        failure = tekton[0].replace("PASS", "FAIL").replace("check=plan", "check=line_123")
        self.assertEqual(len(q.required("typed-inputs")), 12)
        with (tempfile.TemporaryDirectory() as tmp, patch.dict(q.os.environ, RUNNER_TEMP=tmp),
              patch.object(sys, "argv", ["qualification.py", "typed-inputs"]), patch.object(q.os, "chdir"),
              patch.object(q.subprocess, "check_output", return_value=""), patch.object(q.subprocess, "Popen") as popen,
              redirect_stdout(StringIO()) as log):
            proc = popen.return_value.__enter__.return_value
            proc.wait.return_value = 0
            proc.stdout = [line.encode() for line in [*complete, "::notice::private"]]
            q.main()
            self.assertNotIn("private", log.getvalue())
            for lines, reason in (([setup, *argo, *argo, cleanup], "tekton/typed-"),
                                  (complete[:-1], "cleanup"), ([*complete, failure], "Failed typed-inputs")):
                proc.stdout = [line.encode() for line in lines]
                with self.assertRaisesRegex(SystemExit, reason):
                    q.main()

    def test_only_bounded_markers_for_the_selected_engine_and_tool(self):
        line = "PASS case=governed engine=tekton binary=tofu child=CustomRun check=approval_identity"
        args = ("tekton-tofu", "tekton", "tofu")
        self.assertEqual(q.marker(line, *args), line)
        for invalid in (line + " payload", line.replace("tofu", "terraform"), "::notice::private", "PASS"):
            self.assertIsNone(q.marker(invalid, *args))
        output = q.marker("FAIL managed-approval: private", "argo-contracts", "argo", "terraform")
        self.assertIn("FAIL case=managed-approval", output)
        self.assertNotIn("private", output)
        self.assertIn("cleanup", q.required("adoption-pvc"))
        self.assertIn("event", q.required("adoption-pvc"))


if __name__ == "__main__":
    unittest.main()

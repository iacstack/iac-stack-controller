"""Offline reference checks: no real controller, Git, cloud or host mutations."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import runner


class ReferenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="iacstack-reference-test-")
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        root = base / "attempt"
        config = base / "platform.json"
        self.addCleanup(patch.stopall)
        for key, value in {"ROOT": root, "PROJECT": root / "project",
                           "DEPS": root / "dependencies", "VARS": root / "vars.json",
                           "CONFIG": config}.items():
            patch.object(runner, key, value).start()
        patch.dict(os.environ, {"WORKFLOW": "local-test", "IACSTACK_WORKFLOW_UID": "uid-1"}).start()
        self.src = {"repository": "https://example.org/approved.git", "path": "ansible",
                    "version": "1" * 40}
        self.entry = {"sourceRef": self.src, "requiredInputs": ["title"],
                      "optionalInputs": [], "bindingInputs": [], "checkMode": True}
        config.write_text(json.dumps({"approvedSources": [self.entry]}))
        self.req = {"workflow": "local-test", "intentHash": "intent-1",
                    "intent": {"operation": "apply", "deleting": False, "sourceRef": self.src,
                               "inputs": {"title": "Reference test"}}}
        self.cli = patch.object(runner, "cli", return_value=b"").start()
        self.tool = patch.object(runner, "command", return_value=b"").start()
        self.project = Path(__file__).parent / "examples/local-project"
        self.checkout = patch.object(runner, "git_checkout",
                                     side_effect=lambda _: shutil.copytree(self.project, runner.PROJECT)).start()

    def stage(self):
        runner.prepare(self.req)
        with patch.object(runner, "run_playbook", return_value=0):
            runner.check(self.req)
        runner.authorization(self.req)

    def test_source_ref_and_inputs(self):
        wrong = copy.deepcopy(self.req)
        wrong["intent"]["sourceRef"]["version"] = "2" * 40
        with self.assertRaisesRegex(RuntimeError, "SourceNotApproved"):
            runner.resolve(wrong)
        wrong = copy.deepcopy(self.req)
        wrong["pinnedReference"] = "2" * 40
        with self.assertRaisesRegex(RuntimeError, "ReferenceChanged"):
            runner.resolve(wrong)
        wrong = copy.deepcopy(self.req)
        wrong["intent"]["inputs"]["ansible_connection"] = "unreviewed"
        with self.assertRaisesRegex(RuntimeError, "InputOrCheckProfile"):
            runner.resolve(wrong)

    def test_syntax_only_still_requires_claim(self):
        self.entry["checkMode"] = False
        runner.CONFIG.write_text(json.dumps({"approvedSources": [self.entry]}))
        runner.prepare(self.req)
        with patch.object(runner, "run_playbook") as playbook:
            runner.check(self.req)
            playbook.assert_not_called()
        self.assertEqual(runner.read_json(runner.ROOT / "check.json"), {"kind": "SyntaxOnly"})
        runner.authorization(self.req)
        self.assertEqual(self.cli.call_args.args[:2], ("authorization", "request"))

    def test_existing_target_binding_cannot_change(self):
        self.req["binding"] = "different-target"
        with self.assertRaisesRegex(RuntimeError, "TargetBindingChanged"):
            runner.prepare(self.req)
        self.cli.assert_not_called()

    def test_exact_claim_before_apply_and_verified(self):
        self.stage()
        self.assertEqual(runner.read_json(runner.VARS), {"deployment": {"title": "Reference test"}})
        events = []
        def cli(*args):
            events.append(args[:2])
        def playbook(phase):
            events.append((phase,))
            return 0
        with patch.object(runner, "cli", side_effect=cli), patch.object(runner, "run_playbook", side_effect=playbook):
            runner.apply(self.req)
            self.assertEqual(events, [("authorization", "claim"), ("apply",), ("execution", "result")])
            with self.assertRaises(FileExistsError):
                runner.apply(self.req)

    def test_claim_failure_never_runs_playbook(self):
        self.stage()
        with patch.object(runner, "cli", side_effect=RuntimeError("Rejected")), patch.object(runner, "run_playbook") as playbook:
            with self.assertRaises(RuntimeError):
                runner.apply(self.req)
            playbook.assert_not_called()
        self.assertTrue((runner.ROOT / "claim-attempted").is_file())

    def test_modified_bundle_or_evidence_refuses_mutation(self):
        self.stage()
        (runner.ROOT / "check.json").write_text('{"kind":"CheckMode","predictedChangedTasks":9}')
        with self.assertRaisesRegex(RuntimeError, "ProposalChanged"):
            runner.apply(self.req)
        (runner.PROJECT / "playbook.yml").write_text("--- []")
        with self.assertRaisesRegex(RuntimeError, "PreparedBundleChanged"):
            runner.apply(self.req)

    def test_postcondition_failure_does_not_publish_verified(self):
        self.stage()
        self.cli.reset_mock()
        with patch.object(runner, "run_playbook", side_effect=RuntimeError("VerificationFailed")):
            with self.assertRaises(RuntimeError):
                runner.apply(self.req)
        self.cli.assert_called_once()
        self.assertEqual(self.cli.call_args.args[:2], ("authorization", "claim"))

    @unittest.skipUnless(os.environ.get("IACSTACK_LOCAL_ANSIBLE_TEST") == "1", "opt-in actual local runner")
    def test_real_local_ansible_runner(self):
        # The example asserts only its own inputs on localhost (no resource changes).
        runner.prepare(self.req)
        runner.check(self.req)
        runner.authorization(self.req)
        runner.apply(self.req)
        self.assertEqual(self.cli.call_args.args[:2], ("execution", "result"))
        self.assertIn("Verified", self.cli.call_args.args)


if __name__ == "__main__":
    unittest.main()

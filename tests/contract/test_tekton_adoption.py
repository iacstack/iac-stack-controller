"""Offline regression of parity assertions and evidence, never live Kind evidence."""

import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

E2E = Path(__file__).resolve().parents[1] / "e2e"
sys.path.insert(0, str(E2E))
from parity import suite  # noqa: E402
from parity.evidence import report  # noqa: E402


class TektonAdoption(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, D=directory, LAB="offline"):
            path = Path(directory)
            (path / "reference").write_text("1" * 40)
            (path / "runner").write_text("docker.io/library/parity-runner@sha256:" + "2" * 64)
            from parity import lab

            cls.lab = lab

    def setUp(self):
        self.enterContext(patch.object(self.lab, "ENGINE", "tofu", create=True))
        self.enterContext(patch.dict(os.environ, PARITY_REPORT_FD=""))
        self.enterContext(patch.object(self.lab.r, "command", side_effect=AssertionError("not an offline call")))
        self.out = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_public_entry_point_deduplicates_selected_scenarios(self):
        result = subprocess.run(
            [sys.executable, "-B", suite.__file__, "inventory", "--execution-engine", "tekton",
             "--engine", "terraform", "--scenario", "governed", "--scenario", "governed"],
            text=True, capture_output=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), ["governed"])
        self.assertEqual(set(suite.inventory("tekton", [])), set(self.lab.CASES) - {"setup"})

    def test_only_admitted_runner_digest_and_selected_tool(self):
        lab = self.lab
        lab.validate_fixture(lab.REF, lab.RUNNER)
        for ref, runner in [("main", lab.RUNNER), (lab.REF, "runner:v0.6.0"),
                            (lab.REF, lab.RUNNER[:-1]), (lab.REF, lab.RUNNER + ":dev")]:
            with self.assertRaises(ValueError):
                lab.validate_fixture(ref, runner)
        for binary in ("terraform", "tofu"):
            with patch.object(lab, "apply") as apply, patch.object(lab, "get", return_value={"spec": {}}):
                lab.alias("policy-" + binary, binary, "OPA")
                plan, gate, apply_step = apply.call_args.args[0]["spec"]["tasks"]
                self.assertEqual(gate["taskRef"]["kind"], "IaCStackApprovalGate")
                for task in (plan, apply_step):
                    step, = task["taskSpec"]["steps"]
                    self.assertEqual(step["image"], lab.RUNNER)
                    self.assertEqual([e["value"] for e in step["env"] if e["name"] == "PROFILE"], [binary])

    def test_preserved_gate_rejects_replacement_and_conflicting_child(self):
        lab = self.lab
        gate = {"sequence": 2, "intentHash": "hash", "workflowUID": "private-parent",
                "approvalState": "Pending", "approval": {"pending": True, "preview": {"sha256": "private-review"}},
                "children": {"plan": "private-task", "approval": "private-gate"}}
        steps = ("STEP\tNAME\tSUCCEEDED\tNODE_ID\tTYPE\n"
                 "plan\tname\tTrue\tprivate-task\tTaskRun\napproval\tname\tUnknown\tprivate-gate\tCustomRun\n")
        for mutation in ("none", "workflow", "digest", "child", "kind", "claimed"):
            x = copy.deepcopy(gate)
            status = {"observedGeneration": 2, "execution": x}
            output = steps
            if mutation == "workflow":
                x["workflowUID"] = "new"
            if mutation == "digest":
                x["approval"]["preview"]["sha256"] = "changed"
            if mutation == "child":
                output = output.replace("private-task", "new-task")
            if mutation == "kind":
                output = output.replace("CustomRun", "TaskRun")
            if mutation == "claimed":
                status["claim"] = {"workflowUID": gate["workflowUID"]}
            generations = [{"metadata": {"generation": i}} for i in (1, 2)]
            with self.subTest(mutation=mutation), patch.object(lab, "get", side_effect=generations), \
                    patch.object(lab, "patch"), patch.object(lab, "status", return_value=status), \
                    patch.object(lab, "cli", return_value=output):
                if mutation == "none":
                    lab.preserve_gate("private-stack", gate)
                else:
                    with self.assertRaises(AssertionError):
                        lab.preserve_gate("private-stack", gate)
        self.assertEqual(self.out.getvalue().splitlines(), [
            "ASSERT case=governed engine=tekton binary=tofu child=TaskRun check=pinned_plan",
            "ASSERT case=governed engine=tekton binary=tofu child=CustomRun check=schedule_preserves_gate",
        ])

    def test_request_nochanges_requires_bound_terminal_receipt_and_no_apply(self):
        lab = self.lab
        x = {"sequence": 3, "trigger": "RunRequest", "workflowUID": "private-parent",
             "intentHash": "hash", "runRequest": {"uid": "private-request"}, "requestResultReason": "NoChanges"}
        receipt = {"metadata": {"uid": "private-request"}, "status": {
            "phase": "Succeeded", "reason": "NoChanges", "sequence": 3,
            "workflow": {"uid": "private-parent"}, "intentHash": "hash",
        }}
        state = {"execution": x.copy(), "conditions": [{"type": "Ready", "status": "True"}]}
        with patch.object(lab, "done", return_value=x) as done, patch.object(lab, "get", return_value=receipt), \
                patch.object(lab, "cli"), patch.object(lab, "snap", return_value=("same",)), \
                patch.object(lab, "status", return_value=state), patch.object(lab, "assert_steps") as verify:
            self.assertIs(lab.unchanged_request("test", {"sequence": 2}), x)
            done.assert_called_once_with("test", 2, "RunSucceeded")
            verify.assert_called_once_with("test", x, {"plan": "TaskRun"})
            for bad in ({"sequence": 4}, {"trigger": "GitOps"}, {"workflowUID": "other"},
                        {"requestResultReason": "Verified"}):
                with patch.dict(x, bad), self.assertRaises(AssertionError):
                    lab.unchanged_request("test", {"sequence": 2})
            state["execution"]["workflowUID"] = "extra-gitops"
            with self.assertRaises(AssertionError):
                lab.unchanged_request("test", {"sequence": 2})
        self.assertNotIn("private", self.out.getvalue())

    def test_historical_selection_rejects_different_execution(self):
        lab = self.lab
        gate = {"sequence": 2, "children": {"plan": "p", "approval": "g", "apply": "a"}}
        req = {"sequence": 3, "workflowUID": "private-run", "runRequest": {"uid": "private-request"}}
        row = {"sequence": 3, "uid": "private-run", "nativeState": "Succeeded", "runRequest": req["runRequest"]}
        history = {"stackUID": "stack", "namespace": lab.NS, "executionNamespace": lab.EXEC,
                   "engine": "tekton", "latestSequence": 4, "items": [{"sequence": 4}, row]}
        steps = ("STEP\tNAME\tSUCCEEDED\tNODE_ID\tTYPE\nplan\ttask\tTrue\tp\tTaskRun\n"
                 "approval\tgate\tTrue\tg\tCustomRun\napply\ttask\tTrue\ta\tTaskRun\n")
        for uid in ("private-run", "replaced"):
            selected = history | {"items": [row | {"uid": uid}]}
            calls = [json.dumps(history), json.dumps(selected), steps]
            with patch.object(lab, "scheduled", return_value="stack"), patch.object(lab, "cli", side_effect=calls) as cli:
                if uid == "replaced":
                    with self.assertRaises(AssertionError):
                        lab.retained("test", gate, req)
                else:
                    lab.retained("test", gate, req)
                    cli.assert_any_call("status", "test", "--sequence", "3", "-o", "json")
                    cli.assert_any_call("steps", "test", "--verbose", "--sequence", "2")
        self.assertNotIn("private", self.out.getvalue())

    def test_private_logs_cannot_inject_markers_and_failed_cleanup_never_passes(self):
        with self.assertRaises(ValueError):
            report("PASS", "governed\nprivate", "tofu", "ok")

        def run(cmd, *, stdout, env, **kwargs):
            self.assertEqual(env["PARITY_BINARY"], "tofu")
            stdout.write(b"private-output\nPASS case=forged engine=tekton binary=tofu child=none check=scenario\n")
            if cmd[-1] == "tekton":
                (target / "created").touch()
            elif cmd[-1] == "down":
                if fail_cleanup:
                    raise subprocess.CalledProcessError(1, cmd)
            else:
                self.assertEqual(kwargs["pass_fds"], (int(env["PARITY_REPORT_FD"]),))
                return subprocess.CompletedProcess(cmd, 1)

        for fail_cleanup in (False, True):
            with tempfile.TemporaryDirectory() as directory, patch.object(suite.subprocess, "run", side_effect=run), \
                    tempfile.TemporaryFile(mode="w+", encoding="ascii") as out, contextlib.redirect_stdout(out):
                target = Path(directory)
                with self.assertRaises(SystemExit) as result:
                    suite.tekton_regression(target, {"CANDIDATE": "private-head"}, "tofu", ["governed"])
                self.assertEqual(result.exception.code, 1)
                out.seek(0)
                output = out.read()
                self.assertIn("PASS case=setup", output)
                self.assertIn(("FAIL" if fail_cleanup else "PASS") + " case=cleanup", output)
                self.assertNotIn("forged", output)
                self.assertNotIn("private", output)
                self.assertIn("private-output", (target / "private.log").read_text())

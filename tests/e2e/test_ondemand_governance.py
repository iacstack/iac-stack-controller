#!/usr/bin/env python3
"""Offline assertion regressions; these are not live governance evidence."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ondemand_governance as governance


def fixtures(applied=False):
    ref = {"name": "request-a", "uid": "request-uid-a", "baseIntentHash": "a" * 64, "overridesHash": "b" * 64}
    base = {"metadata": {"name": governance.STACK, "uid": "stack-uid", "generation": 3}, "spec": {"inputs": {"cidr": governance.BASELINE}}}
    precondition = {"name": governance.STACK, "uid": "stack-uid", "generation": 3, "revisionAnnotation": ""}
    request = {"metadata": {"name": ref["name"], "uid": ref["uid"]}, "spec": {"stackRef": precondition, "runtimeOverrides": {"cidr": governance.CHANGE}},
               "status": {"baseIntentHash": ref["baseIntentHash"], "overridesHash": ref["overridesHash"], "intentHash": "c" * 64,
                          "stackRef": copy.deepcopy(precondition),
                          "workflow": {"name": "workflow-a", "namespace": governance.WORKFLOWS, "uid": "workflow-uid-a"}}}
    intent = {"workflow": "workflow-a", "intentHash": "c" * 64,
              "intent": {"uid": "stack-uid", "generation": 3, "inputs": {"cidr": governance.CHANGE}, "runRequest": ref}}
    nodes = {name: {"displayName": name, "type": "Pod", "phase": "Succeeded"} for name in ("plan", "opa", "decision", "authorize")}
    for name in ("apply", "verify"):
        nodes[name] = {"displayName": name, "type": "Pod" if applied else "Skipped", "phase": "Succeeded" if applied else "Skipped"}
    workflow = {"metadata": {"name": "workflow-a", "uid": "workflow-uid-a"},
                "spec": {"arguments": {"parameters": [{"name": "intent", "value": json.dumps(intent)}]}},
                "status": {"phase": "Succeeded", "nodes": nodes}}
    stack = {**copy.deepcopy(base), "status": {"execution": {"workflow": "workflow-a", "workflowUID": "workflow-uid-a",
              "intentHash": "c" * 64, "runRequest": copy.deepcopy(ref), "baseIntent": {"inputs": copy.deepcopy(base["spec"]["inputs"])}}}}
    return request, workflow, stack, base


class IndividualGovernanceAssertions(unittest.TestCase):
    def test_current_grant_and_old_accepted_decision_are_not_silent_success(self):
        _, workflow, stack, _ = fixtures()
        stack["status"]["claim"] = {"workflow": "historical-workflow"}
        governance.assert_unclaimed(stack, workflow)
        for mutate in (lambda s: s["status"]["execution"].update(authorization="unexpected-grant"),
                       lambda s: s["status"]["claim"].update(workflow="workflow-a")):
            invalid = copy.deepcopy(stack)
            mutate(invalid)
            with self.assertRaises(AssertionError):
                governance.assert_unclaimed(invalid, workflow)
        record = {"metadata": {"name": "approval-a", "uid": "approval-uid-a"},
                  "spec": {"nodeID": "gate-a", "decision": "Approve", "workflowUID": "workflow-uid-a", "planID": "d" * 64}}
        stack["status"]["execution"]["acceptedApproval"] = {
            "recordUID": "approval-uid-a", "recordName": "approval-a", "workflowUID": "workflow-uid-a",
            "planID": "d" * 64, "nodeID": "gate-a", "decision": "Approve"}
        governance.assert_accepted_decision(stack, workflow, record, "d" * 64)
        for key, value in (("recordUID", "old-record"), ("workflowUID", "old-workflow"), ("planID", "e" * 64)):
            invalid = copy.deepcopy(stack)
            invalid["status"]["execution"]["acceptedApproval"][key] = value
            with self.assertRaises(AssertionError):
                governance.assert_accepted_decision(invalid, workflow, record, "d" * 64)
        stale_record = copy.deepcopy(record)
        stale_record["spec"]["workflowUID"] = "old-workflow"
        with self.assertRaises(AssertionError):
            governance.assert_accepted_decision(stack, workflow, stale_record, "d" * 64)

    def test_partial_failure_reports_every_checkpoint_without_raw_error(self):
        with tempfile.TemporaryDirectory() as directory:
            lab = SimpleNamespace(args=SimpleNamespace(engine="terraform"), diagnostics=Path(directory))
            with patch.object(governance, "_run", side_effect=AssertionError("private-payload")):
                with self.assertRaises(AssertionError):
                    governance.run(lab)
            text = (Path(directory) / "ondemand-governance.json").read_text()
            report = json.loads(text)
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual([item["case"] for item in report["cases"]], list(governance.CHECKPOINTS))
            self.assertEqual(report["cases"][0]["status"], "FAIL")
            self.assertTrue(all(item["status"] == "NOT_RUN" for item in report["cases"][1:]))
            self.assertNotIn("private-payload", text)

    def test_real_envelope_bindings_require_exact_nonempty_identity(self):
        governance.assert_binding(*fixtures())
        mutations = {
            "empty-request-uid": lambda r, w, s, b: r["metadata"].update(uid=""),
            "empty-workflow-uid": lambda r, w, s, b: w["metadata"].update(uid=""),
            "wrong-request-workflow": lambda r, w, s, b: r["status"]["workflow"].update(uid="other"),
            "wrong-stack-workflow": lambda r, w, s, b: s["status"]["execution"].update(workflowUID="other"),
            "missing-request-binding": lambda r, w, s, b: s["status"]["execution"].pop("runRequest"),
            "bad-base-digest": lambda r, w, s, b: r["status"].update(baseIntentHash="bad"),
            "wrong-observed-base-uid": lambda r, w, s, b: r["status"]["stackRef"].update(uid="another-stack"),
            "changed-base-spec": lambda r, w, s, b: s["spec"]["inputs"].update(cidr=governance.CHANGE),
            "changed-base-generation": lambda r, w, s, b: s["metadata"].update(generation=4),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                values = fixtures()
                mutate(*values)
                with self.assertRaises(AssertionError):
                    governance.assert_binding(*values)
        values = fixtures()
        envelope = json.loads(values[1]["spec"]["arguments"]["parameters"][0]["value"])
        envelope["intent"]["inputs"]["cidr"] = governance.DENIED
        values[1]["spec"]["arguments"]["parameters"][0]["value"] = json.dumps(envelope)
        with self.assertRaises(AssertionError):
            governance.assert_binding(*values)

    def test_no_apply_requires_positive_complete_nodes(self):
        governance.assert_steps(fixtures()[1], applied=False)
        governance.assert_steps(fixtures(applied=True)[1], applied=True)
        mutations = {
            "empty-nodes": lambda w: w["status"].update(nodes={}),
            "missing-plan": lambda w: w["status"]["nodes"].pop("plan"),
            "missing-skipped-apply": lambda w: w["status"]["nodes"].pop("apply"),
            "missing-skipped-verify": lambda w: w["status"]["nodes"].pop("verify"),
            "running-workflow": lambda w: w["status"].update(phase="Running"),
            "apply-pod-ran": lambda w: w["status"]["nodes"]["apply"].update(type="Pod", phase="Succeeded"),
        }
        for label, mutate in mutations.items():
            with self.subTest(label=label):
                workflow = fixtures()[1]
                mutate(workflow)
                with self.assertRaises(AssertionError):
                    governance.assert_steps(workflow, applied=False)

    def test_overlay_preserves_original_plan_policy_and_integrity_flow(self):
        original = yaml.safe_load((HERE / "fixtures/governed/workflowtemplate.yaml").read_text())
        before = copy.deepcopy(original)
        adapted = governance.managed_template(original)
        self.assertEqual(original, before)
        old = {step["name"]: step for step in original["spec"]["templates"]}
        new = {step["name"]: step for step in adapted["spec"]["templates"]}
        for name in set(old) - {"execute", "approval", "apply"}:
            self.assertEqual(new[name], old[name], name)
        apply = copy.deepcopy(new["apply"])
        self.assertEqual(apply["container"]["env"].pop(), {"name": "IACSTACK_WORKFLOW_UID", "value": "{{workflow.uid}}"})
        self.assertEqual(apply, old["apply"])
        self.assertEqual(new["approval"]["outputs"], old["approval"]["outputs"])
        self.assertEqual(new["approval"]["suspend"], old["approval"]["suspend"])
        step = next(group[0] for group in new["execute"]["steps"] if group[0]["name"] == "approval-request")
        self.assertIn("RequireApproval", step["when"])
        self.assertEqual(new["individual-review"]["outputs"]["parameters"][0]["globalName"], "approval-request")

    def test_review_script_refuses_invalid_hash_or_missing_uid_before_cli(self):
        script = HERE / "fixtures/ondemand-governance/approval-request.sh"
        subprocess.run(["bash", "-n", str(script)], check=True)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cli = root / "iacstack"
            cli.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$CALLS"\n')
            cli.chmod(0o755)
            env = {**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "INTENT": "{}", "WORKFLOW": "workflow-a",
                   "IACSTACK_WORKFLOW_UID": "workflow-uid-a", "PLAN_HASH": "a" * 64, "CALLS": str(root / "calls")}
            result = subprocess.run(["bash", str(script)], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0)
            self.assertEqual((root / "calls").read_text().splitlines(),
                             ["approval", "request", "--plan-id", "a" * 64, "--artifact", "plan-review", "--ttl", "15m"])
            for override in ({"PLAN_HASH": "invalid"}, {"PLAN_HASH": ""}, {"IACSTACK_WORKFLOW_UID": ""}):
                with self.subTest(override=override):
                    (root / "calls").unlink()
                    result = subprocess.run(["bash", str(script)], env={**env, **override}, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((root / "calls").exists())
                    # Keep each negative independent; no prior successful invocation is reused.
                    (root / "calls").touch()


if __name__ == "__main__":
    unittest.main()

"""Offline checks only. Live results come from the protected workflow."""
import hashlib
import unittest
from unittest.mock import MagicMock
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import CASES, Lab, assert_same_drift_review
from v050.profile import assert_refused_key, assert_terminal_replay
from rfc.check import inspect


class AdoptionAssertions(unittest.TestCase):
    def test_drift_edits_require_observation_without_replacement(self):
        approval = dict(workflowUID="uid", nodeID="gate", planID="plan", recordName="record",
                        preview={"sha256": "digest"}, pending=True)
        gate = dict(workflowUID="uid", trigger="DriftCheck", sequence=2, attempt=0,
                    workflow="run", intentHash="hash", closure="Active", approvalState="Pending",
                    approval=approval)

        def stack(generation, rec):
            return dict(metadata=dict(uid="stack", generation=generation), spec=dict(reconciliation=rec),
                        status=dict(execution=gate, observedGeneration=generation))

        lab = MagicMock()
        lab.get.side_effect = [stack(1, dict(driftCheckInterval="90s")),
                               stack(2, dict(driftCheckInterval="90s", retryPolicy=dict(strategy="None"))),
                               stack(3, dict(retryPolicy=dict(strategy="None")))]
        Lab.edit_pending_drift(lab, "stack", gate)
        self.assertEqual(lab.k.call_count, 2)
        for update in (dict(sequence=3), dict(workflowUID="replacement"), dict(cancelling=True),
                       dict(approval=dict(approval, planID="new")),
                       dict(approval=dict(approval, preview={"sha256": "changed"}))):
            with self.assertRaises(AssertionError):
                assert_same_drift_review(gate, {"execution": dict(gate, **update)})
        with self.assertRaises(AssertionError):
            assert_same_drift_review(gate, {"execution": gate, "claim": {"workflowUID": "uid"}})

    def test_completed_and_refused_request_projections(self):
        ref = dict(uid="stack", generation=3)
        status = dict(phase="Succeeded", workflow={"uid": "native"}, sequence=7, attempt=0,
                      intentHash="digest", closure="Confirmed", finishedAt="timestamp")
        request = dict(metadata=dict(uid="request"), spec=dict(stackRef=ref), status=status)
        view = dict(status, submission="Existing", controllerObserved=True, uid="request", stack=ref)
        assert_terminal_replay(request, view, request)
        for update in (dict(submission="Created"), dict(closure="Unknown"), dict(sequence=8),
                       dict(workflow={"uid": "new"}), dict(runtimeOverrides={})):
            with self.assertRaises(AssertionError):
                assert_terminal_replay(request, dict(view, **update), request)
        rejected = dict(phase="Rejected", closure="NotStarted", reason="InvalidOverrides",
                        invalidKey="workflow")
        assert_refused_key(rejected)
        for update in (dict(invalidKey="other"), dict(sequence=8), dict(runtimeOverrides={})):
            with self.assertRaises(AssertionError):
                assert_refused_key(dict(rejected, **update))


class Source(unittest.TestCase):
    def test_cumulative_scope_and_experimental_isolation(self):
        self.assertEqual(len(CASES["full"]), 15)
        self.assertEqual(CASES["rfc"][0], "upgrade")
        self.assertFalse(set(CASES["tekton"]) & set(CASES["full"]))

    def test_read_real_contract_by_commit_only(self):
        sha = "e" * 40
        event = dict(name="compose-producer", version="v1", sha256=hashlib.sha256(b"contract-v1").hexdigest())
        spec = dict(alias="compose-direct", operation="Check", stackRef={"name":"compose-consumer"}, upstream=event)
        payload = dict(version="v1", spec=spec, resolvedSource=dict(reference=sha,binding="s3:private"))
        fetch = MagicMock()
        result = fetch.return_value.__enter__.return_value
        result.status = 200
        result.geturl.return_value = f"https://raw.githubusercontent.com/iacstack/iac-stack-controller/{sha}/tests/eks/rfc/expected.txt"
        result.read.return_value = b"contract-v1\n"
        self.assertEqual(inspect(payload,sha,fetch),"NoChanges")
        event["sha256"] = "f" * 64
        self.assertEqual(inspect(payload,sha,fetch),"ChangesDetected")
        result.read.return_value = b"unexpected"
        with self.assertRaises(ValueError):
            inspect(payload,sha,fetch)
        fetch.reset_mock()
        with self.assertRaises(ValueError):
            inspect(payload,"main",fetch)
        spec["operation"] = "Apply"
        with self.assertRaises(ValueError):
            inspect(payload,sha,fetch)
        fetch.assert_not_called()

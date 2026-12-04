"""Offline checks for the real EKS fixture renderer; never call AWS or Kubernetes."""
import json
import os
from pathlib import Path
import subprocess
from contextlib import nullcontext
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from run import CASES, Lab, NAMES


SETTINGS = {
    "EKS_TEST_ENGINE": "terraform",
    "AWS_REGION": "us-east-1",
    "AWS_ACCOUNT_ID": "123456789012",
    "EKS_CLUSTER_NAME": "iacstack-e2e-checked",
    "EKS_LAB_BUCKET": "iacstack-e2e-private",
    "EKS_RUNNER_ROLE_ARN": "arn:aws:iam::123456789012:role/iacstack-e2e-runner",
    "EKS_VPC_ID": "vpc-01234",
    "EKS_SESSION_ID": "checked",
    "EKS_TEST_RUN_ID": "12345-1-terraform",
    "EKS_SESSION_PREFIX": "iacstack-eks-e2e/checked",
    "GITHUB_SHA": "1" * 40,
    "EKS_TEST_OUTPUT_DIR": "/tmp",
}
for key in ("CONTROLLER", "TERRAFORM"):
    SETTINGS[f"EKS_{key}_IMAGE"] = (
        "123456789012.dkr.ecr.us-east-1.amazonaws.com/iacstack-e2e@sha256:" + "1" * 64
    )


class TestFixture(unittest.TestCase):
    def source(self, variant):
        return (Path("tests/eks/adoption/workflow.yaml") if variant == "adoption" else
                Path("examples/composable-pipeline") / variant / "workflow.yaml")

    def prepare_lab(self):
        with patch.dict(os.environ, SETTINGS):
            lab = Lab()
        lab.configs = {f"iacstack-compose-{cm}": f"iacstack-compose-{cm}-hash"
                       for cm in ("scripts", "settings", "policy")}
        lab.templates = {f"iacstack-compose-{variant}": yaml.safe_load(self.source(variant).read_text())
                         for variant in (*NAMES, "adoption")}
        return lab

    def test_full_contains_all_workflows_and_disruption(self):
        self.assertEqual(set(CASES["full"]), set(NAMES) |
                         {"aws-state", "approval-guards", "drift-and-isolation", "interruption", "adoption", "terminal", "supersession"})

    def test_terminal_review_uses_public_plugin_and_exact_current_plan(self):
        lab = self.prepare_lab()
        name, plan_id, uid = "compose-terminal", "0" * 64, "fixture-uid"
        gate = {"workflow": "current-workflow", "workflowUID": uid,
                "recordName": "approval-name", "planID": plan_id}
        run = {"approvalState": "Pending", "approval": gate}
        result = {
            ("get", "iacstacks"): f"NAME STATUS WORKFLOW\n{name} ExecutionWaiting {gate['workflow']}\n",
            ("get", "iacstack"): json.dumps({"status": {"execution": run}}),
            ("iacstack", "plan"): "kubernetes_config_map_v1.example from-old-value to-new-value",
            ("iacstack", "approve"): "approval/created",
        }
        calls = []

        def terminal(*args, env):
            self.assertEqual(args[0], "kubectl")
            self.assertEqual(env["IACSTACK_ARGO_URL"], "https://127.0.0.1:1234")
            self.assertNotIn("AWS_ACCESS_KEY_ID", env)
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, stdout=result[args[1:3]])

        with patch.object(lab, "delete_plan_pod") as deleted, patch.object(lab, "get", return_value={
            "spec": {"planID": plan_id, "workflowUID": uid, "fields": {"chg": "CHG-EKS-TERMINAL"}}
        }), patch.object(lab, "argo_forward", return_value=nullcontext("https://127.0.0.1:1234")), \
                patch.object(lab, "terminal_identity", return_value=nullcontext({"KUBECONFIG": "fixture"})), \
                patch("run.command", side_effect=terminal):
            lab.terminal_review(name, run, ("from-old-value", "to-new-value"))
            deleted.assert_called_once_with(run)
            self.assertEqual(calls[-1], ("kubectl", "iacstack", "approve", name, lab.ns,
                                         "--plan-id", plan_id, "--field", "chg=CHG-EKS-TERMINAL"))
            result[("iacstack", "plan")] = "missing desired changes"
            calls.clear()
            with self.assertRaisesRegex(AssertionError, "did not include"):
                lab.terminal_review(name, run, ("from-old-value", "to-new-value"))
            self.assertNotIn(("iacstack", "approve"), [call[1:3] for call in calls])

    def test_refuses_non_lab_prefix_and_mutable_images(self):
        for bad in ({"EKS_SESSION_PREFIX": "test"}, {"EKS_TERRAFORM_IMAGE": "test:latest"},
                    {"EKS_TEST_RUN_ID": "../main"}):
            with patch.dict(os.environ, SETTINGS | bad), self.assertRaises(AssertionError):
                Lab()

    def test_pod_identity_read_failure_stops_before_using_aws_test_fixtures(self):
        lab = self.prepare_lab()
        lab.apply = Mock()
        lab.get = Mock(return_value={"status": {"phase": "Failed"}})
        lab.k = Mock(return_value=subprocess.CompletedProcess([], 0, "runner-read ec2:DescribeNetworkInterfaces FAIL", ""))
        with patch("builtins.print"), self.assertRaisesRegex(AssertionError, "AWS read preflight failed"):
            lab.identity()
        manifest = lab.apply.call_args.args[0]
        self.assertEqual(manifest["spec"]["serviceAccountName"], lab.sa)
        probe = manifest["spec"]["containers"][1]
        self.assertEqual(probe["name"], "permissions")
        self.assertIn("ec2 describe-network-interfaces", probe["command"][-1])
        self.assertNotIn("delete-network-interface", probe["command"][-1])
        lab.k.assert_called_once_with("logs", "assert-pod-identity", "-c", "permissions", check=False)

    def test_collects_failed_workflow_pod_logs_only(self):
        def pod(name, phase, workflow=None):
            labels = {"workflows.argoproj.io/workflow": workflow} if workflow else {}
            return {"metadata": {"name": name, "labels": labels}, "status": {"phase": phase}}

        lab = self.prepare_lab()
        lab.k = Mock(return_value=subprocess.CompletedProcess([], 0, "private-message", ""))
        with tempfile.TemporaryDirectory() as temp:
            lab.output = Path(temp)
            lab.failed_pod_logs([pod("ok", "Succeeded", "workflow"),
                                 pod("unrelated", "Failed"), pod("failed", "Failed", "workflow")])
            self.assertIn("private-message", (lab.output / "failed-pods.log").read_text())
        lab.k.assert_called_once()
        self.assertEqual(lab.k.call_args.args[:2], ("logs", "failed"))

    def test_destroy_fails_on_terminal_result_instead_of_waiting_until_timeout(self):
        lab = self.prepare_lab()
        for method in ("new", "submit", "state", "no_lock", "patch", "k"):
            setattr(lab, method, Mock())
        lab.gate = Mock(side_effect=[{"sequence": 1}, {"sequence": 2}])
        lab.done = Mock(return_value={"sequence": 1})
        lab.security_groups = Mock(side_effect=[[], [{"IpPermissions": [], "IpPermissionsEgress": []}]])
        lab.get = Mock(return_value={"status": {"execution": {
            "sequence": 2, "finishedAt": "now", "result": "Failed", "reason": "WorkflowFailed",
        }}})
        with self.assertRaisesRegex(AssertionError, "IaCStack destroy did not finish: Failed, WorkflowFailed"):
            lab.aws_state()

    def test_explicit_rendered_templates_share_s3_workspace_privately(self):
        lab = self.prepare_lab()
        with tempfile.TemporaryDirectory() as temp:
            for variant in (*NAMES, "aws", "expires", "adoption"):
                base = "manual" if variant in ("aws", "expires", "adoption") else variant
                obj = lab.workflow_template(variant, base, apply=False)
                spec = obj["spec"]
                self.assertNotIn("volumeClaimTemplates", spec)
                self.assertEqual(spec["serviceAccountName"], "iacstack-e2e-runner")
                self.assertEqual(obj["metadata"]["namespace"], lab.ns)
                stages = {x["name"]: x for x in spec["templates"]}
                workspace = [a for a in stages["plan"]["outputs"]["artifacts"] if a["name"] == "planned"][0]
                self.assertTrue(workspace["s3"]["useSDKCreds"])
                self.assertIn("/workspace/", workspace["s3"]["key"])
                if variant == "manual":
                    self.assertEqual({"plan-review", "plan-review-text", "planned"},
                                     {a["name"] for a in stages["plan"]["outputs"]["artifacts"]})
                if command := os.getenv("EKS_ARGO_LINT"):
                    path = Path(temp) / f"{variant}.yaml"
                    path.write_text(yaml.safe_dump(obj))
                    subprocess.run([command, "lint", "--offline", str(path)], check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()

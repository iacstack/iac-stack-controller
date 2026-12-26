"""Offline checks for the real EKS fixture renderer; never call AWS or Kubernetes."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from contextlib import nullcontext
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from run import CASES, Lab, NAMES, POLICY_GATE_STACK_NAMES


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
                         {"aws-state", "approval-guards", "drift-and-isolation", "interruption", "adoption", "terminal", "supersession", "apply-interruption", "policy-gate", "reconciliation-triggers"})

    def test_policy_gate_is_in_full_and_can_run_alone(self):
        self.assertEqual(CASES["policy-gate"], ("policy-gate",))
        self.assertIn("policy-gate", CASES["full"])
        self.assertNotIn("policy-gate", CASES["smoke"])
        with patch.dict(os.environ, dict(SETTINGS, EKS_TEST_SUITE="policy-gate",
                                            EKS_POLICY_GATE_IMAGE="example:test")):
            with self.assertRaisesRegex(AssertionError, "immutable candidate image"):
                Lab()

    def test_policy_gate_stack_names_match_shared_execution_context_guard(self):
        guard_script = Path("examples/composable-pipeline/scripts/helpers/execution-context.sh")
        guards = [line for line in guard_script.read_text().splitlines()
                  if line.startswith('[[ "$stack" =~ ')]
        self.assertEqual(len(guards), 1)
        self.assertEqual(len(set(POLICY_GATE_STACK_NAMES)), 6)
        for name in (*POLICY_GATE_STACK_NAMES, "pg-allow"):
            with self.subTest(name=name):
                result = subprocess.run(["bash", "-ec", 'stack="$1"\n' + guards[0], "guard", name],
                                        check=False)
                self.assertEqual(result.returncode, 1 if name == "pg-allow" else 0)

    def test_policy_gate_uses_private_saved_plan_and_existing_approval(self):
        lab = self.prepare_lab()
        lab.policy_gate_image = lab.images[lab.engine]
        regular = lab.workflow_template("opa", "opa", apply=False)
        for variant, expected in (("pg-uat", "uat"), ("pg-production", "production"), ("pg-invalid", "uat")):
            with self.subTest(variant=variant):
                workflow = lab.workflow_template(variant, "opa", apply=False)
                templates = {t["name"]: t for t in workflow["spec"]["templates"]}
                gate = templates["opa"]
                self.assertEqual(gate["container"]["image"], lab.policy_gate_image)
                env = {e["name"]: e["value"] for e in templates["plan"]["container"]["env"]}
                self.assertEqual(env["EKS_POLICY_GATE_ENVIRONMENT"], expected)
                self.assertEqual(env["EKS_POLICY_GATE_INVALID_CONTEXT"], str(variant == "pg-invalid").lower())
                planned = next(a for a in templates["plan"]["outputs"]["artifacts"] if a["name"] == "planned")
                self.assertEqual(gate["inputs"]["artifacts"], [planned])
                self.assertEqual(templates["apply"]["inputs"]["artifacts"], [planned])
                orig = {t["name"]: t for t in regular["spec"]["templates"]}
                for name in ("governed-change", "review", "apply-approved", "apply"):
                    self.assertEqual(templates[name], orig[name])

    def test_policy_gate_reuses_combined_scan_and_authorization(self):
        lab = self.prepare_lab()
        lab.policy_gate_image = lab.images[lab.engine]
        original = lab.workflow_template("combined", "combined", apply=False)
        variant = lab.workflow_template("pg-combined", "combined", apply=False)
        base = {t["name"]: t for t in original["spec"]["templates"]}
        test = {t["name"]: t for t in variant["spec"]["templates"]}
        for name in ("scan-change", "checkov", "governed-change", "review", "apply-approved", "apply"):
            self.assertEqual(test[name], base[name])
        self.assertEqual(test["opa"]["inputs"]["artifacts"], test["checkov"]["inputs"]["artifacts"])
        self.assertEqual(test["opa"]["container"]["args"], ["/lab/policy-gate/evaluate.sh"])
        self.assertEqual(len([t for t in test.values() if t.get("container", {}).get("args") ==
                             ["/lab/policy-gate/evaluate.sh"]]), 1)

    def test_smoke_and_full_share_the_public_terminal_scenario(self):
        self.assertIn("terminal", CASES["smoke"])
        self.assertIn("terminal", CASES["full"])
        lab = self.prepare_lab()
        workflow = lab.workflow_template("terminal", "manual", apply=False)
        templates = {t["name"]: t for t in workflow["spec"]["templates"]}
        names = [step["name"] for group in templates["pipeline"]["steps"] for step in group]
        self.assertLess(names.index("team-check"), names.index("review"))
        step = templates["approval-request"]
        self.assertEqual(step["inputs"]["artifacts"][0]["path"], "/tmp/published.txt")
        self.assertEqual(dict((v["name"], v["value"]) for v in step["container"]["env"])["IACSTACK_WORKFLOW_UID"], "{{workflow.uid}}")
        self.assertEqual({a["name"] for a in templates["team-check"]["outputs"]["artifacts"]},
                         {"team-report", "team-notes"})
        self.assertEqual(workflow["spec"]["artifactRepositoryRef"],
                         {"configMap": "lab-artifacts", "key": "s3"})

    def test_terminal_requests_verbose_steps_and_requires_one_succeeded_pod_id(self):
        lab = self.prepare_lab()
        name = "compose-terminal"
        header = "STEP\tNAME\tSTATE\tNODE_ID\tTYPE\n"
        row = "team-check\twf.team-check\tSucceeded\twf-42\tPod\n"
        terminal = {}
        with patch("run.command", return_value=Mock(stdout=header + row)) as cmd:
            self.assertEqual(lab.terminal_check_node(name, terminal), "wf-42")
            cmd.assert_called_once_with("kubectl", "iacstack", "steps", name, "--verbose", env=terminal)
        for bad in ("STEP\tSTATE\nteam-check\tSucceeded\n", header + row + row,
                    header + row.replace("Succeeded", "Failed"), header + row.replace("Pod", "Suspend"),
                    header + row.replace("wf-42", "")):
            with self.subTest(steps=bad), patch("run.command", return_value=Mock(stdout=bad)) as cmd:
                with self.assertRaisesRegex(AssertionError, "steps"):
                    lab.terminal_check_node(name, terminal)
                cmd.assert_called_once()

    def test_terminal_review_uses_public_plugin_and_exact_current_plan(self):
        lab = self.prepare_lab()
        name, plan_id, uid = "compose-terminal", "0" * 64, "fixture-uid"
        report = "kubernetes_config_map_v1.example from-old-value to-new-value"
        digest = hashlib.sha256(report.encode()).hexdigest()
        gate = {"workflow": "current-workflow", "workflowUID": uid, "preview": {"workflowUID":uid,"sha256":digest},
                "recordName": "approval-name", "planID": plan_id}
        run = {"approvalState": "Pending", "approval": gate}
        result = {
            ("get", "iacstacks"): f"NAME STATUS WORKFLOW\n{name} ExecutionWaiting {gate['workflow']}\n",
            ("get", "iacstack"): json.dumps({"status": {"execution": run}}),
            ("iacstack", "plan"): report,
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
            "spec": {"planID": plan_id, "workflowUID": uid, "reviewDigest":digest, "fields": {"chg": "CHG-EKS-TERMINAL"}}
        }), patch.object(lab, "argo_forward", return_value=nullcontext("https://127.0.0.1:1234")), \
                patch.object(lab, "terminal_identity", return_value=nullcontext({"KUBECONFIG": "fixture"})), \
                patch("run.command", side_effect=terminal):
            lab.terminal_review(name, run, ("from-old-value", "to-new-value"))
            deleted.assert_called_once_with(run)
            self.assertEqual(calls[-1], ("kubectl", "iacstack", "approve", name, "-n", lab.ns,
                                         "--plan-id", plan_id, "--field", "chg=CHG-EKS-TERMINAL"))
            result[("iacstack", "plan")] = "missing desired changes"
            calls.clear()
            with self.assertRaisesRegex(AssertionError, "preview does not match"):
                lab.terminal_review(name, run, ("from-old-value", "to-new-value"))
            self.assertNotIn(("iacstack", "approve"), [call[1:3] for call in calls])
            gate["preview"]["sha256"] = hashlib.sha256(result[("iacstack", "plan")].encode()).hexdigest()
            with self.assertRaisesRegex(AssertionError, "did not include"):
                lab.terminal_review(name, run, ("from-old-value", "to-new-value"))
            self.assertNotIn(("iacstack", "approve"), [call[1:3] for call in calls])

    def test_interruption_hook_forwards_graceful_signal_to_engine(self):
        # No Terraform/AWS execution: prove a real TERM reaches the fake child
        # as exactly one SIGINT and the wrapper reports an interrupted Apply.
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            engine = target / "engine"
            engine.write_text(
                "#!/usr/bin/env python3\nimport pathlib, signal, sys\n"
                "def interrupted(*args):\n"
                "    with pathlib.Path('interrupt').open('a') as handle: handle.write('INT\\n')\n"
                "    sys.exit(1)\n"
                "signal.signal(signal.SIGINT, interrupted)\n"
                "pathlib.Path('ready').touch()\n"
                "while True: signal.pause()\n")
            engine.chmod(0o700)
            hook = Path("tests/eks/suite/interruption/forward.sh").resolve()
            env = os.environ | {"IAC_ENGINE": str(engine), "module": "tests/eks/suite/interruption", "plan": "fake"}
            proc = subprocess.Popen(["bash", "-e", str(hook)], cwd=target, env=env, start_new_session=True)
            try:
                expires = time.monotonic() + 5
                while not (target / "ready").is_file() and time.monotonic() < expires:
                    time.sleep(0.02)
                self.assertTrue((target / "ready").is_file(), "fake Apply did not start")
                proc.send_signal(signal.SIGTERM)
                self.assertEqual(proc.wait(timeout=5), 143)
                self.assertEqual((target / "interrupt").read_text(), "INT\n")
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)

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

    def test_failed_setup_cleanup_before_engine_install(self):
        lab = self.prepare_lab()
        lab.suite = "tekton-native"
        lab.namespace_created, lab.association = True, "owned"
        lab.k, lab.a = Mock(), Mock()
        lab.close()
        lab.k.assert_called_once_with("delete", "namespace", lab.ns, "--wait=true", "--timeout=120s", timeout=135)
        self.assertEqual(lab.a.call_args.args[-1], "owned")

    def test_failed_probe_recovery_requires_matching_binding_failed_pod_and_no_engine(self):
        lab = self.prepare_lab()
        lab.suite = "tekton-native"
        ns = "iacstack-e2e-123456789-1-terraform"
        def response(obj):
            return subprocess.CompletedProcess([], 0, json.dumps(obj), "")
        for case in ("wrong-account", "active", "installed", "ok"):
            lab.a = Mock(side_effect=[
                response(dict(associations=[dict(associationId="pid")])),
                response(dict(association=dict(clusterName=lab.cluster, namespace=ns, associationId="pid",
                                              roleArn="other" if case == "wrong-account" else lab.role,
                                              serviceAccount=lab.sa))), None, response(dict(associations=[]))])
            pod = dict(metadata=dict(name="assert-pod-identity", namespace=ns), spec=dict(serviceAccountName=lab.sa),
                       status=dict(phase="Running" if case == "active" else "Failed"))
            with patch("run.command", side_effect=[response(dict(items=[pod])),
                       Mock(stdout="crd" if case == "installed" else ""), None, Mock(stdout="")]) as k:
                if case == "ok":
                    lab.recover_failed_probe("123456789-1")
                    self.assertEqual(k.call_args_list[2].args[:4], ("kubectl", "delete", "namespace", ns))
                    self.assertEqual(lab.a.call_args_list[2].args[-1], "pid")
                else:
                    with self.assertRaises(AssertionError):
                        lab.recover_failed_probe("123456789-1")
                    self.assertFalse(any("delete" in c.args for c in k.call_args_list))
                    self.assertFalse(any("delete-pod-identity-association" in c.args for c in lab.a.call_args_list))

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

    def test_deletion_policy_selected_at_creation_only_for_destroy_fixtures(self):
        lab = self.prepare_lab()
        lab.bind, lab.apply = Mock(), Mock()
        for name, destroy, policy in (("ordinary", False, "Retain"), ("aws", True, "Destroy")):
            lab.new(name, "aws", aws=True, **({"destroy_on_delete": True} if destroy else {}))
            self.assertEqual(lab.apply.call_args.args[0]["spec"]["lifecycle"]["deletionPolicy"], policy)

    def destroy_fixture(self):
        lab = self.prepare_lab()
        lab.names.append("owned")
        stable = dict(sequence=1, workflowUID="apply", reason="Verified", closure="Confirmed",
                      result="Ready", finishedAt="now", intent=dict(operation="apply", uid="stack", generation=1))
        stack = dict(metadata=dict(uid="stack", generation=1), spec=dict(lifecycle=dict(deletionPolicy="Destroy")),
                     status=dict(execution=stable.copy()))
        pending = dict(sequence=2, workflowUID="destroy", approvalState="Pending",
                       intent=dict(operation="destroy", uid="stack", deleting=True),
                       approval=dict(pending=True, workflowUID="destroy"))
        lab.get, lab.active, lab.k = Mock(return_value=stack), Mock(return_value=pending), Mock()
        return lab, stable, stack, pending

    def test_destroy_uses_direct_delete_and_only_a_new_matching_gate(self):
        lab, stable, _, pending = self.destroy_fixture()
        self.assertEqual(lab.destroy_gate("owned", stable), pending)
        lab.k.assert_called_once_with("delete", "iacstack", "owned", "--wait=false")

    def test_destroy_refuses_stale_or_uncertain_source_before_delete(self):
        for change in ({"workflowUID": "other"}, {"closure": "Unknown"}, {"sequence": 3}):
            lab, stable, stack, _ = self.destroy_fixture()
            stack["status"]["execution"].update(change)
            with self.assertRaisesRegex(AssertionError, "current verified Apply"):
                lab.destroy_gate("owned", stable)
            lab.k.assert_not_called()

    def test_destroy_refuses_wrong_gate_or_cancelled_apply(self):
        for change in ({"operation": "apply"}, {"uid": "replacement"}, {"deleting": False}, {}):
            lab, stable, _, pending = self.destroy_fixture()
            pending["intent"].update(change)
            if not change:
                pending["approval"]["workflowUID"] = "different"
            with self.assertRaisesRegex(AssertionError, "new matching Destroy"):
                lab.destroy_gate("owned", stable)
        lab, stable, _, _ = self.destroy_fixture()
        lab.active.return_value = dict(sequence=2, phase="Cancelled", finishedAt="now",
                                       intent=dict(operation="apply", uid="stack"))
        with self.assertRaisesRegex(AssertionError, "terminal state before managed gate"):
            lab.destroy_gate("owned", stable)

    def test_destroy_fails_on_terminal_result_instead_of_waiting_until_timeout(self):
        lab = self.prepare_lab()
        for method in ("new", "submit", "state", "no_lock", "patch", "k"):
            setattr(lab, method, Mock())
        lab.gate = Mock(return_value={"sequence": 1, "workflow": "fixture-workflow"})
        lab.destroy_gate = Mock(return_value={"sequence": 2})
        lab.workflow = Mock(return_value={"metadata": {"namespace": lab.ns},
                                          "spec": {"serviceAccountName": lab.sa}})
        lab.k = Mock(return_value=subprocess.CompletedProcess([], 0, json.dumps({"items": [
            {"metadata": {"namespace": lab.ns}, "spec": {"serviceAccountName": lab.sa}}
        ]}), ""))
        lab.done = Mock(return_value={"sequence": 1})
        lab.security_groups = Mock(side_effect=[[], [{"IpPermissions": [], "IpPermissionsEgress": []}]])
        lab.get = Mock(return_value={"status": {"execution": {
            "sequence": 2, "finishedAt": "now", "result": "Failed", "reason": "WorkflowFailed",
        }}})
        with self.assertRaisesRegex(AssertionError, "IaCStack destroy did not finish: Failed, WorkflowFailed"):
            lab.aws_state()
        lab.new.assert_called_once_with("compose-aws-state", "aws", aws=True, destroy_on_delete=True)
        lab.patch.assert_not_called()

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

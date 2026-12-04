"""Exercise live progress without credentials, AWS or Kubernetes."""
import io
import os
import subprocess
from contextlib import redirect_stderr
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import run


class ProgressTests(unittest.TestCase):
    def test_command_statuses_and_no_raw_args_or_output(self):
        secret = "DO_NOT_PRINT"
        with patch.dict(os.environ, {"EKS_PROGRESS_FD": "3"}), patch.object(run.os, "write") as write:
            for code, check in ((0, True), (2, False), (3, True)):
                with patch.object(run.subprocess, "run", return_value=subprocess.CompletedProcess([], code, secret, secret)):
                    args = ("kubectl", "-n", secret, f"--as={secret}", "create", "token", secret)
                    if code == 3:
                        with self.assertRaises(RuntimeError):
                            run.command(*args, data=secret, check=check)
                    else:
                        run.command(*args, data=secret, check=check)
            with patch.object(run.subprocess, "run", side_effect=subprocess.TimeoutExpired([secret], 1)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    run.command("aws", "--region", secret, "ec2", "delete-security-group", secret)
        messages = b"".join(call.args[1] for call in write.call_args_list).decode()
        for marker in ("kubectl create", "status=PASS", "status=PROBE_NONZERO", "status=FAIL", "status=TIMEOUT"):
            self.assertIn(marker, messages)
        self.assertNotIn(secret, messages)

    def test_artifact_http_status_requires_fixed_curl_marker(self):
        self.assertEqual(run.artifact_http_status("curl: (22) private\niacstack_http=404\n"), "404")
        self.assertEqual(run.artifact_http_status("iacstack_http=000\n"), "000")
        self.assertEqual(run.artifact_http_status("private 403 escaped"), "unavailable")
        self.assertEqual(run.artifact_http_status("iacstack_http=999\n"), "unavailable")

    def test_argo_500_proof_requires_exact_namespace_workflow_and_outsider(self):
        log = (
            'level=error msg="Artifact Server returned internal error" '
            'error="workflows.argoproj.io \\"w1\\" is forbidden: User '
            '\\"system:serviceaccount:ns1:outsider\\" cannot get resource '
            '\\"workflows\\" in API group \\"argoproj.io\\" in the namespace \\"ns1\\""'
        )
        self.assertTrue(run.argo_logged_workflow_rbac_denial(log, "w1", "ns1"))
        self.assertFalse(run.argo_logged_workflow_rbac_denial(log, "w2", "ns1"))
        self.assertFalse(run.argo_logged_workflow_rbac_denial(log, "w1", "ns2"))
        self.assertFalse(run.argo_logged_workflow_rbac_denial(log.replace(":outsider", ":reader"), "w1", "ns1"))
        self.assertFalse(run.argo_logged_workflow_rbac_denial(
            'level=error msg="Artifact Server returned internal error" error="storage failed"', "w1", "ns1"))

    def test_successful_poll_does_not_spam_but_failure_is_visible(self):
        with patch.object(run, "progress") as progress, patch.object(run.subprocess, "run") as execute:
            execute.return_value = subprocess.CompletedProcess([], 0, "", "")
            run.command("kubectl", "-n", "lab", "get", "pods")
            progress.assert_not_called()
            execute.return_value = subprocess.CompletedProcess([], 1, "", "")
            run.command("kubectl", "-n", "lab", "get", "pods", check=False)
            self.assertIn("status=PROBE_NONZERO", progress.call_args.args[0])

    def test_setup_failure_marks_scenarios_not_run(self):
        with tempfile.TemporaryDirectory() as temp:
            results = Path(temp) / "results.tsv"
            lab = Mock(namespace_created=False)
            lab.setup.side_effect = RuntimeError("private traces")
            env = {"EKS_TEST_ENGINE": "tofu", "EKS_TEST_SUITE": "smoke", "EKS_PUBLIC_RESULTS": str(results)}
            with patch.dict(os.environ, env), patch.object(run, "Lab", return_value=lab), \
                 patch.object(run, "progress") as progress, redirect_stderr(io.StringIO()):
                self.assertEqual(run.main(), 1)
            events = [call.args[0] for call in progress.call_args_list]
            self.assertEqual(sum("status=NOT_RUN" in event for event in events), len(run.CASES["smoke"]) + 1)
            self.assertNotIn("private traces", "\n".join(events))
            self.assertIn("tofu-aws-state\tNOT_RUN", results.read_text())

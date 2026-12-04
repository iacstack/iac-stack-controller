"""Guardrails exercised through the same shell entry points as GitHub Actions."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class SessionGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.calls = self.work / "aws.calls"
        aws = self.work / "aws"
        aws.write_text(
            '#!/bin/sh\n'
            'printf "%s\\n" "$*" >> "$AWS_TEST_CALLS"\n'
            'case "$1 $2" in\n'
            ' "sts get-caller-identity") echo "$FAKE_AWS_ACCOUNT" ;;\n'
            ' "cloudformation describe-stack-events") echo "{}" ;;\n'
            ' *) exit 99 ;;\n'
            'esac\n'
        )
        aws.chmod(0o700)
        self.env = dict(
            os.environ,
            PATH=f"{self.work}:{os.environ['PATH']}",
            AWS_TEST_CALLS=str(self.calls),
            AWS_REGION="us-east-1",
            AWS_ACCOUNT_ID="123456789012",
            EKS_LAB_BUCKET="e2e-test-fixture-bucket",
            EKS_SESSION_ID="alpha3-01",
            EKS_TEST_OUTPUT_DIR=str(self.work / "private"),
            EKS_PUBLIC_RESULTS=str(self.work / "results.tsv"),
            GITHUB_STEP_SUMMARY=str(self.work / "github.md"),
            OUTCOME="success",
            EKS_OPERATION="down",
            FAKE_AWS_ACCOUNT="123456789012",
        )

    def run_script(self, name, **overrides):
        return subprocess.run(
            ["bash", str(HERE / name)],
            env=self.env | overrides,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_mismatched_account_does_not_call_cloudformation(self):
        result = self.run_script("session.sh", FAKE_AWS_ACCOUNT="111111111111")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls.read_text(), "sts get-caller-identity --query Account --output text\n")

    def test_invalid_session_does_not_call_aws(self):
        self.assertNotEqual(self.run_script("session.sh", EKS_SESSION_ID="../other").returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_cluster_creation_is_private_without_a_placeholder_cidr(self):
        template = (HERE / "cluster.yaml").read_text()
        session = (HERE / "session.sh").read_text()
        self.assertIn("EndpointPrivateAccess: true", template)
        self.assertIn("EndpointPublicAccess: false", template)
        self.assertNotIn("PublicAccessCidrs", template)
        self.assertNotIn("ParameterKey=ApiCidr", session)
        self.assertIn("endpointPublicAccess=true,endpointPrivateAccess=true,publicAccessCidrs=$ip", session)

    def test_destroy_requires_exact_session_confirmation(self):
        result = self.run_script("session.sh", EKS_DESTROY_CONFIRM="iacstack-e2e-wrong")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("delete-stack", self.calls.read_text())

    def test_github_summary_ignores_raw_diagnostic_rows(self):
        (self.work / "results.tsv").write_text(
            "manual-reject\tPASS\nwrong|field\tPASS\nprivate-test\t11223344\n"
        )
        result = self.run_script("report.sh", EKS_OPERATION="test", EKS_TEST_RUN_ID="1-1")
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = (self.work / "github.md").read_text()
        self.assertIn("| manual-reject | PASS |", summary)
        self.assertNotIn("11223344", summary)
        self.assertNotIn("wrong|field", summary)


if __name__ == "__main__":
    unittest.main()

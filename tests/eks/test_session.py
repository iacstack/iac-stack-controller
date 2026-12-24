"""Guardrails exercised through the same shell entry points as GitHub Actions."""
import json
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
            ' "cloudformation describe-stacks") if [ "$ARCHIVED" = 1 ] && [ "$4" != owned ]; then echo "(ValidationError) does not exist" >&2; exit 254; fi; [ -n "$LAB_RECORD" ] && echo "$LAB_RECORD" ;;\n'
            ' "cloudformation delete-stack") : ;;\n'
            ' "cloudformation list-stack-resources") if [ "$ARCHIVED" = 1 ]; then echo "$ARCHIVE_LIST"; exit; fi; [ "$CFN_LIST_DENY" != 1 ] || exit 254; echo \'{"StackResourceSummaries":[{"ResourceType":"AWS::EC2::VPC","PhysicalResourceId":"vpc-01234"}]}\' ;;\n'
            ' "ec2 describe-instances") [ "$INVENTORY_DENY" != 1 ] || exit 254; echo \'{"Reservations":[]}\' ;;\n'
            ' "ec2 describe-vpcs") echo \'{"Vpcs":[]}\' ;;\n'
            ' "ec2 describe-subnets") echo \'{"Subnets":[]}\' ;;\n'
            ' "ec2 describe-network-interfaces") echo \'{"NetworkInterfaces":[]}\' ;;\n'
            ' "ec2 describe-security-groups") echo \'{"SecurityGroups":[]}\' ;;\n'
            ' "ec2 describe-route-tables") echo \'{"RouteTables":[]}\' ;;\n'
            ' "ec2 describe-internet-gateways") echo \'{"InternetGateways":[]}\' ;;\n'
            ' "s3 cp") echo "$MANIFEST" > "$4" ;;\n'
            ' "ec2 describe-volumes") echo \'{"Volumes":[]}\' ;;\n'
            ' "ec2 describe-nat-gateways") [ "$3" = --filter ] || exit 252; echo \'{"NatGateways":[]}\' ;;\n'
            ' "eks describe-cluster") echo "(ResourceNotFoundException)" >&2; exit 254 ;;\n'
            ' "cloudformation wait") exit "${WAIT_STATUS:-0}" ;;\n'
            ' "s3api list-object-versions") echo "{}" ;;\n'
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
            EKS_CANDIDATE_SHA="a" * 40,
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

    def test_workspace_cleanup_only_after_successful_teardown(self):
        record = json.dumps({"Stacks": [{"StackId": "owned", "Tags": [
            {"Key": "IaCStackLab", "Value": "eks-e2e"},
            {"Key": "IaCStackSession", "Value": "alpha3-01"},
            {"Key": "IaCStackCandidate", "Value": self.env["EKS_CANDIDATE_SHA"]},
        ]}]})
        options = {"EKS_DESTROY_CONFIRM": "iacstack-e2e-alpha3-01", "LAB_RECORD": record}
        failure = self.run_script("session.sh", **options, WAIT_STATUS="1")
        self.assertNotEqual(failure.returncode, 0)
        self.assertNotIn("list-object-versions", self.calls.read_text())
        self.calls.unlink()
        result = self.run_script("session.sh", **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text()
        self.assertLess(calls.index("stack-delete-complete"), calls.index("list-object-versions"))
        self.assertIn("--expected-bucket-owner 123456789012", calls)
        self.assertIn("--prefix iacstack-eks-e2e/alpha3-01/workspace/", calls)

    def test_resume_uses_only_verified_archived_stack_and_never_deletes_again(self):
        cluster = "iacstack-e2e-alpha3-01"
        record = {"Stacks": [{"StackId": "owned", "StackName": cluster, "StackStatus": "DELETE_COMPLETE",
                  "Tags": [{"Key": "IaCStackLab", "Value": "eks-e2e"},
                           {"Key": "IaCStackSession", "Value": "alpha3-01"},
                           {"Key": "IaCStackCandidate", "Value": self.env["EKS_CANDIDATE_SHA"]}]}]}
        resources = {"StackResourceSummaries": [
            {"ResourceStatus": "DELETE_COMPLETE", "ResourceType": "AWS::EC2::" + kind, "PhysicalResourceId": uid}
            for kind, uid in [("VPC", "vpc-01234"), ("InternetGateway", "igw-01234")]]}
        options = dict(EKS_DESTROY_CONFIRM=cluster, ARCHIVED="1", ARCHIVE_LIST=json.dumps(resources),
                       MANIFEST=json.dumps(dict(stack="owned", session="alpha3-01", account=self.env["AWS_ACCOUNT_ID"],
                                                region=self.env["AWS_REGION"], expires=1)))
        result = self.run_script("session.sh", LAB_RECORD=json.dumps(record), **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text()
        self.assertNotIn("delete-stack", calls)
        self.assertIn("describe-stacks --stack-name owned", calls)
        self.assertIn("Name=internet-gateway-id,Values=igw-01234", calls)
        self.assertIn("Name=tag:eks:cluster-name,Values=" + cluster, calls)
        self.assertIn("s3api list-object-versions", calls)
        self.assertFalse((self.work / "private/v050-inventory-before.json").exists())
        record["Stacks"][0]["StackStatus"] = "DELETE_IN_PROGRESS"
        self.calls.unlink()
        self.assertNotEqual(self.run_script("session.sh", LAB_RECORD=json.dumps(record), **options).returncode, 0)
        self.assertNotIn("s3api list-object-versions", self.calls.read_text())

    def test_inventory_read_denial_does_not_prevent_owned_stack_teardown(self):
        record = json.dumps({"Stacks": [{"StackId": "owned", "Tags": [
            {"Key": "IaCStackLab", "Value": "eks-e2e"},
            {"Key": "IaCStackSession", "Value": "alpha3-01"},
            {"Key": "IaCStackCandidate", "Value": self.env["EKS_CANDIDATE_SHA"]},
        ]}]})
        result = self.run_script("session.sh", EKS_DESTROY_CONFIRM="iacstack-e2e-alpha3-01",
                                 LAB_RECORD=record, INVENTORY_DENY="1")
        self.assertNotEqual(result.returncode, 0)
        calls = self.calls.read_text()
        self.assertIn("cloudformation delete-stack --stack-name owned", calls)
        self.assertIn("stack-delete-complete", calls)
        self.assertNotIn("s3api list-object-versions", calls)

    def test_cloudformation_inventory_denial_still_attempts_delete_wait_and_eks_absence(self):
        record = json.dumps({"Stacks": [{"StackId": "owned", "Tags": [
            {"Key": "IaCStackLab", "Value": "eks-e2e"},
            {"Key": "IaCStackSession", "Value": "alpha3-01"},
            {"Key": "IaCStackCandidate", "Value": self.env["EKS_CANDIDATE_SHA"]},
        ]}]})
        result = self.run_script("session.sh", EKS_DESTROY_CONFIRM="iacstack-e2e-alpha3-01",
                                 LAB_RECORD=record, CFN_LIST_DENY="1")
        self.assertNotEqual(result.returncode, 0)
        calls = self.calls.read_text()
        self.assertIn("cloudformation list-stack-resources --stack-name owned", calls)
        self.assertIn("cloudformation delete-stack --stack-name owned", calls)
        self.assertIn("stack-delete-complete", calls)
        self.assertIn("eks describe-cluster --name iacstack-e2e-alpha3-01", calls)
        self.assertNotIn("s3api list-object-versions", calls)
        blocked = json.loads((self.work / "private/v050-inventory-blocked.json").read_text())
        self.assertEqual(blocked["status"], "BLOCKED")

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

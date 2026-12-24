import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from diagnostics import summarize, summarize_pods, summarize_session, summarize_suite, summarize_workload


class DiagnosticsTest(unittest.TestCase):

    def test_session_report_uses_only_fixed_labels(self):
        rows = summarize_session(
            "An error occurred (AccessDenied) when calling the ListObjectVersions operation: "
            "arn:private-account SENSITIVE_BUCKET\n"
            "An error occurred (ImageNotFoundException) when calling the DescribeImages operation: "
            "EXPECTED_PREBUILD_PROBE\n"
            "ERROR: failed to push SECRET_AUTH_TOKEN"
        )
        self.assertEqual(rows, [
            "- The Docker build reported a registry push failure.",
            "- AWS authorization failed during `ListObjectVersions`.",
        ])
        self.assertEqual(summarize_session("raw credential fixture"),
                         ["- No allowlisted session error was identified."])

    def test_tekton_workload_classification_omits_names_and_messages(self):
        pod = dict(metadata=dict(labels={"tekton.dev/pipelineRun": "private", "tekton.dev/pipelineTask": "plan"}),
                   status=dict(containerStatuses=[dict(name="step-main", state=dict(terminated=dict(exitCode=1, message="private")))]))
        self.assertEqual(summarize_workload({"pods":{"items":[pod]}}), ["- Tekton plan failed (generic)."])

    def test_session_diagnose_reads_only_the_selected_object(self):
        root = Path(__file__).resolve().parents[2]
        workflow = (root / ".github/workflows/eks-homologation.yml").read_text()
        policy = workflow.split("inline-session-policy:", 1)[1].split("- name: Diagnose", 1)[0]
        self.assertIn('"Action":"s3:GetObject"', policy)
        self.assertNotIn("*", policy)
        self.assertEqual(policy.count('"Resource"'), 1)
        self.assertIn("inputs.evidence_kind == 'session-log' && 'session.log'", policy)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            aws = directory / "aws"
            aws.write_text(
                "#!/bin/bash\n"
                "set -eu\n"
                'printf "%s\\n" "$*" >> "$MOCK_CALLS"\n'
                'if [[ "$1 $2" == "sts get-caller-identity" ]]; then\n'
                '  echo "$AWS_ACCOUNT_ID"; exit 0\n'
                "fi\n"
                '[[ "$1 $2" == "s3api get-object" ]]\n'
                '[[ "$*" == *"iacstack-eks-e2e/sample/evidence/50542260168-1/session.log"* ]]\n'
                'printf "%s\\n" "Error: INSTALLATION FAILED: SECRET_EVIDENCE_PAYLOAD" > "${@: -1}"\n'
            )
            aws.chmod(0o700)
            summary = directory / "summary"
            calls = directory / "aws-calls"
            env = {**os.environ, "PATH": f"{directory}:{os.environ['PATH']}",
                   "EKS_SESSION_ID": "sample", "EKS_EVIDENCE_RUN": "50542260168-1",
                   "EKS_EVIDENCE_KIND": "session-log", "EKS_LAB_BUCKET": "private-fixture",
                   "AWS_ACCOUNT_ID": "123456789012", "EKS_TEST_OUTPUT_DIR": str(directory),
                   "GITHUB_STEP_SUMMARY": str(summary), "MOCK_CALLS": str(calls)}
            subprocess.run(["bash", "tests/eks/diagnose.sh"], cwd=root, env=env, check=True)
            self.assertEqual(calls.read_text().splitlines(), [
                "sts get-caller-identity --query Account --output text",
                "s3api get-object --bucket private-fixture --key "
                "iacstack-eks-e2e/sample/evidence/50542260168-1/session.log "
                "--expected-bucket-owner 123456789012 " + str(directory / "private-evidence"),
            ])
            self.assertIn("Helm failed installing or upgrading Argo.", summary.read_text())
            self.assertNotIn("SECRET_EVIDENCE_PAYLOAD", summary.read_text())
            calls.unlink()
            env["EKS_EVIDENCE_KIND"] = "../session.log"
            refused = subprocess.run(["bash", "tests/eks/diagnose.sh"], cwd=root, env=env)
            self.assertEqual(refused.returncode, 2)
            self.assertFalse(calls.exists())

    def event(self, reason, status="CREATE_FAILED"):
        return {"StackEvents": [{"ResourceType": "AWS::EKS::Nodegroup",
                                 "ResourceStatus": status, "ResourceStatusReason": reason}]}

    def test_precise_known_eks_service_role_without_raw_text(self):
        rows = summarize(self.event(
            "User: private is not authorized to perform: iam:GetRole on resource: "
            "arn:aws:iam::123456789012:role/aws-service-role/eks-nodegroup.amazonaws.com/"
            "AWSServiceRoleForAmazonEKSNodegroup because no identity policy allows it. SECRET_PAYLOAD"))
        self.assertIn("AWSServiceRoleForAmazonEKSNodegroup", rows[0])
        self.assertNotIn("123456789012", rows[0])
        self.assertNotIn("SECRET_PAYLOAD", rows[0])

    def test_exact_lab_role_or_unknown_marker(self):
        self.assertIn("iacstack-e2e-eks-cluster", summarize(self.event(
            "not authorized to perform: iam:GetRole on resource: role iacstack-e2e-eks-cluster because"))[0])
        unknown = summarize(self.event("not authorized: iam:GetRole on resource: role iacstack-e2e-eks-cluster-private"))
        self.assertIn("not on the public allowlist", unknown[0])
        self.assertNotIn("cluster-private", unknown[0])

    def test_alternate_aws_denial(self):
        self.assertIn("iam:GetRole", summarize(self.event(
            "NodeGroup validation failed: iam:GetRole does not have permission for "
            "role iacstack-e2e-eks-cluster because of policy."))[0])

    def test_service_role_formatted_as_path(self):
        for resource in (
            "role /aws-service-role/eks-nodegroup.amazonaws.com/AWSServiceRoleForAmazonEKSNodegroup",
            "role arn:aws:iam::123456789012:role/aws-service-role/eks-nodegroup.amazonaws.com/AWSServiceRoleForAmazonEKSNodegroup",
        ):
            with self.subTest(resource=resource):
                row = summarize(self.event("iam:GetRole denied on resource: " + resource))[0]
                self.assertIn("for `AWSServiceRoleForAmazonEKSNodegroup`", row)
                self.assertNotIn("123456789012", row)

    def test_eks_validates_service_linked_role_before_nodegroup_create(self):
        resource = "AWSServiceRoleForAmazonEKSNodegroup"
        reason = (
            f"Failed to validate if SLR: {resource} already exists "
            "due to missing permissions for 'iam:GetRole' (private metadata)"
        )
        row = summarize(self.event(reason))[0]
        self.assertIn(f"`iam:GetRole` denied for `{resource}`", row)
        self.assertNotIn("private metadata", row)

    def test_pod_report_keeps_provider_and_claim_details_private(self):
        result = summarize_pods("Error deleting Security Group: DeleteSecurityGroup / private token\n"
                                "AccessDenied: secret-value\nprazo para obter o claim expirou")
        self.assertEqual(len(result), 4)
        self.assertIn("- The AWS provider failed to delete the security group.", result)
        self.assertIn("- The IaCStack CLI authorization claim timed out.", result)
        self.assertNotIn("private", "\n".join(result))
        self.assertNotIn("secret-value", "\n".join(result))

    def test_pod_report_identifies_only_the_denied_ec2_action(self):
        result = summarize_pods("operation error EC2: DescribeNetworkInterfaces, StatusCode: 403, "
                                "api error UnauthorizedOperation: private-arn\n"
                                "operation error EC2: private_action, api error UnauthorizedOperation\n"
                                "checking DescribeSecurityGroups")
        self.assertIn("- AWS denied `ec2:DescribeNetworkInterfaces`.", result)
        self.assertNotIn("AWS denied `ec2:DescribeSecurityGroups`", "\n".join(result))
        self.assertNotIn("private", "\n".join(result))

    def test_suite_reports_only_allowlisted_labels(self):
        result = summarize_suite(
            "AssertionError: State lock leaked\nNoSuchMetadata: private\n"
            "An error occurred (AccessDenied): secret ARN and state"
        )
        self.assertIn("- The test found an S3 state lock after the workflow completed.", result)
        self.assertIn("- AWS error code: `AccessDenied`", result)
        self.assertNotIn("secret", "\n".join(result))

    def test_workload_failure_reveals_no_private_metadata(self):
        result = summarize_workload({"workflows": {"items": [{"status": {
            "phase": "Failed", "nodes": {"private-pod": {
                "type": "Pod", "phase": "Failed", "templateName": "plan",
                "message": "AccessDenied: secret-token",
            }},
        }}]}})
        self.assertIn("- A workflow container failed in step `plan`.", result)
        self.assertIn("- AWS reported AccessDenied.", result)
        self.assertNotIn("secret-token", "\n".join(result))

    def test_workload_correlates_static_lifecycle_values_without_emitting_inputs(self):
        def workflow(operation, step):
            return {"spec": {"arguments": {"parameters": [
                {"name": "intent", "value": json.dumps({
                    "intent": {"operation": operation, "stack": "private-stack"},
                })},
            ]}}, "status": {"phase": "Failed", "nodes": {
                "private-pod": {"type": "Pod", "phase": "Failed", "templateName": step},
            }}}
        result = summarize_workload({"workflows": {"items": [
            workflow("destroy", "apply"), workflow("apply", "validate"),
            workflow("PRIVATE_BAD_OP", "PRIVATE_BAD_STEP"),
        ]}})
        self.assertIn("- The `destroy` workflow container failed in step `apply`.", result)
        self.assertIn("- The `apply` workflow container failed in step `validate`.", result)
        self.assertIn("- A workflow container failed in step `other`.", result)
        self.assertNotIn("private", "\n".join(result))
        self.assertNotIn("PRIVATE", "\n".join(result))

    def test_cancelled_and_known_service_status(self):
        self.assertEqual(summarize(self.event("Resource creation cancelled")), [])
        self.assertIn("instances did not join", summarize(self.event("ErrorCode: NodeCreationFailure"))[0])

    def test_policy_gate_diagnostic_reports_static_labels_only(self):
        private = 'DO_NOT_EMIT_DIAGNOSTIC_FIXTURE'
        result = summarize_pods('Policy Gate evaluation failed; no deploy decision. ' + private)
        self.assertIn('- The Policy Gate CLI failed before producing a deploy decision.', result)
        self.assertNotIn(private, '\n'.join(result))
        status = {'workflows': {'items': [{'status': {'phase': 'Failed', 'nodes': {
            'test-node': {'type': 'Pod', 'phase': 'Failed', 'templateName': 'opa',
                          'message': private},
        }}}]}}
        result = summarize_workload(status)
        self.assertIn('- A workflow container failed in step `opa`.', result)
        self.assertNotIn(private, '\n'.join(result))

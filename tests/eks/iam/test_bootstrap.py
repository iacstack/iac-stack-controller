"""Offline guardrail tests for the IAM bootstrap (the AWS CLI never executes)."""
import argparse
import json
import subprocess
import unittest
from unittest.mock import patch

import bootstrap


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.args = argparse.Namespace(
            account="123456789012", region="us-east-1", bucket="private-disposable-lab",
            actor_id="42", branch=["test/alpha3-eks-homologation", "test/second"],
            runner_sa="iacstack-e2e-runner", runner_namespace_glob="iacstack-e2e-*",
            argo_server_sa="argo-workflows-server", argo_namespace="argo-workflows",
            profile="never-used",
        )
        self.cfg = bootstrap.make_configuration(self.args)

    def test_oidc_pins_actor_repository_environment_and_each_branch(self):
        trust = self.cfg["trust"]["github"]["Statement"][0]
        claims = trust["Condition"]["StringEquals"]
        prefix = bootstrap.PROVIDER + ":"
        self.assertEqual(claims[prefix + "aud"], "sts.amazonaws.com")
        self.assertEqual(claims[prefix + "actor_id"], "42")
        self.assertEqual(claims[prefix + "repository_id"], bootstrap.REPO_ID)
        self.assertEqual(claims[prefix + "repository_owner_id"], bootstrap.OWNER_ID)
        self.assertIn(
            f"repo:iacstack@{bootstrap.OWNER_ID}/iac-stack-controller@{bootstrap.REPO_ID}:environment:aws-e2e",
            claims[prefix + "sub"],
        )
        self.assertEqual(claims[prefix + "ref"], [
            "refs/heads/test/alpha3-eks-homologation", "refs/heads/test/second",
        ])

    def test_runtime_iam_only_reads_the_cluster_and_node_roles_and_passes_precreated_roles(self):
        gh = self.cfg["inline"]["github"]
        self.assertLessEqual(len(json.dumps(gh, separators=(",", ":"))), 10240)
        get_role_statements = []
        for statement in gh["Statement"]:
            actions = statement["Action"]
            actions = actions if isinstance(actions, list) else [actions]
            for a in actions:
                if a.lower().startswith("iam:"):
                    self.assertNotIn("*", json.dumps(statement["Resource"]))
                    if a == "iam:GetRole":
                        resources = statement["Resource"]
                        get_role_statements.extend(resources if isinstance(resources, list) else [resources])
                    else:
                        self.assertEqual(a, "iam:PassRole")
                        self.assertIn("iam:PassedToService", statement["Condition"]["StringEquals"])
        self.assertCountEqual(get_role_statements, [
            "arn:aws:iam::123456789012:role/iacstack-e2e-eks-cluster",
            "arn:aws:iam::123456789012:role/iacstack-e2e-eks-node",
        ])

    def test_diagnostics_policy_has_only_scoped_reads(self):
        rows = bootstrap.diagnostics_policy(self.args.account, self.args.region, self.args.bucket)["Statement"]
        by_sid = {row["Sid"]: row for row in rows}
        actions = {action for row in rows for action in (
            row["Action"] if isinstance(row["Action"], list) else [row["Action"]]
        )}
        self.assertEqual(actions, {
            "cloudformation:DescribeStacks", "cloudformation:DescribeStackEvents",
            "cloudformation:DescribeStackResources", "cloudformation:ListStackResources",
            "iam:GetRole", "iam:ListRolePolicies", "iam:GetRolePolicy",
            "iam:ListAttachedRolePolicies", "s3:ListBucket", "s3:GetObject",
        })
        self.assertEqual(by_sid["ReadNamedLabStacks"]["Resource"],
                         "arn:aws:cloudformation:us-east-1:123456789012:stack/iacstack-e2e-*/*")
        self.assertCountEqual(by_sid["ReadLabRoles"]["Resource"], [
            f"arn:aws:iam::123456789012:role/{r}" for r in bootstrap.ROLE_NAMES.values()
        ])
        self.assertEqual(by_sid["ListEvidenceAndState"]["Condition"]["StringLike"]["s3:prefix"],
                         ["iacstack-eks-e2e/*/evidence/*", "iacstack-eks-e2e/*/state/*"])
        self.assertEqual(by_sid["ListEvidenceAndState"]["Resource"], "arn:aws:s3:::private-disposable-lab")
        self.assertEqual(by_sid["ReadEvidenceAndState"]["Resource"],
                         ["arn:aws:s3:::private-disposable-lab/iacstack-eks-e2e/*/evidence/*",
                          "arn:aws:s3:::private-disposable-lab/iacstack-eks-e2e/*/state/*"])
        blocked = [f"iacstack-eks-e2e/*/{name}/*" for name in ("workspace", "artifacts")]
        self.assertEqual(by_sid["ListEvidenceAndState"]["Condition"]["StringNotLike"]["s3:prefix"], blocked)
        self.assertEqual(by_sid["DenyNonDiagnosticData"]["Effect"], "Deny")
        self.assertEqual(by_sid["DenyNonDiagnosticData"]["Resource"],
                         [f"arn:aws:s3:::private-disposable-lab/{path}" for path in blocked])
        for sid in ("ReadEvidenceAndState", "ListEvidenceAndState"):
            self.assertEqual(by_sid[sid]["Condition"]["StringEquals"]["s3:ResourceAccount"], self.args.account)
        self.assertNotIn("ReadLabRoles", json.dumps(self.cfg["inline"]))

    def test_artifact_identity_does_not_read_state_or_workspace_or_write_objects(self):
        artifact = self.cfg["inline"]["artifact"]["Statement"]
        self.assertNotIn("state/", json.dumps(artifact))
        self.assertNotIn("workspace/", json.dumps(artifact))
        self.assertNotIn("s3:PutObject", json.dumps(artifact))
        self.assertIn("iacstack-eks-e2e/*/artifacts/*", json.dumps(artifact))

    def test_only_runner_gets_workspace_object_and_prefix_permissions(self):
        runner = self.cfg["inline"]["runner"]["Statement"]
        github = self.cfg["inline"]["github"]["Statement"]
        expected = "arn:aws:s3:::private-disposable-lab/iacstack-eks-e2e/*/workspace/*"
        data = next(entry for entry in runner if entry["Sid"] == "StateArtifactsAndWorkspace")
        self.assertIn("s3:GetObject", data["Action"])
        self.assertIn("s3:PutObject", data["Action"])
        self.assertIn(expected, data["Resource"])
        reads = next(entry for entry in runner if entry["Sid"] == "ListRunnerSubpaths")
        self.assertIn("iacstack-eks-e2e/*/workspace/*", reads["Condition"]["StringLike"]["s3:prefix"])
        self.assertNotIn("workspace/", json.dumps(github))
        self.assertNotIn("EKS_EBS_CSI_ROLE_ARN", self.cfg["variables"])

    def test_wrong_aws_account_stops_before_first_write(self):
        with patch.object(
            bootstrap.subprocess, "run",
            return_value=subprocess.CompletedProcess(
                ["aws"], 0, '{"Account":"000000000000"}', ""
            ),
        ) as run:
            with self.assertRaisesRegex(bootstrap.AwsError, "No changes made"):
                bootstrap.bootstrap(self.args, self.cfg)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][1:3], ["sts", "get-caller-identity"])


if __name__ == "__main__":
    unittest.main()

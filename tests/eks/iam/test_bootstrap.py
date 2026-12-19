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

    def test_runtime_iam_only_reads_lab_roles_and_passes_precreated_roles(self):
        gh = self.cfg["inline"]["github"]
        self.assertLessEqual(len(json.dumps(gh, separators=(",", ":"))), 10240)
        reads = {
            "iam:GetRole", "iam:ListRolePolicies", "iam:GetRolePolicy", "iam:ListAttachedRolePolicies",
        }
        allowed = {f"arn:aws:iam::123456789012:role/{r}" for r in bootstrap.ROLE_NAMES.values()}
        seen = set()
        for statement in gh["Statement"]:
            actions = statement["Action"]
            actions = actions if isinstance(actions, list) else [actions]
            if statement["Sid"] == "ReadEKSNodegroupServiceRole":
                self.assertEqual(actions, ["iam:GetRole"])
                self.assertEqual(
                    statement["Resource"],
                    "arn:aws:iam::123456789012:role/aws-service-role/eks-nodegroup.amazonaws.com/"
                    "AWSServiceRoleForAmazonEKSNodegroup",
                )
                continue
            for a in actions:
                if a.lower().startswith("iam:"):
                    self.assertNotIn("*", json.dumps(statement["Resource"]))
                    if a in reads:
                        self.assertEqual(set(statement["Resource"]), allowed)
                        seen.add(a)
                    else:
                        self.assertEqual(a, "iam:PassRole")
                        self.assertIn("iam:PassedToService", statement["Condition"]["StringEquals"])
        self.assertEqual(seen, reads)
        self.assertEqual(sum(x["Sid"] == "ReadEKSNodegroupServiceRole" for x in gh["Statement"]), 1)

    def test_artifact_identity_does_not_read_state_or_workspace_or_write_objects(self):
        artifact = self.cfg["inline"]["artifact"]["Statement"]
        self.assertNotIn("state/", json.dumps(artifact))
        self.assertNotIn("workspace/", json.dumps(artifact))
        self.assertNotIn("s3:PutObject", json.dumps(artifact))
        self.assertIn("iacstack-eks-e2e/*/artifacts/*", json.dumps(artifact))

    def test_only_runner_reads_and_writes_workspace_payloads(self):
        runner = self.cfg["inline"]["runner"]["Statement"]
        github = self.cfg["inline"]["github"]["Statement"]
        expected = "arn:aws:s3:::private-disposable-lab/iacstack-eks-e2e/*/workspace/*"
        data = next(entry for entry in runner if entry["Sid"] == "StateArtifactsAndWorkspace")
        self.assertIn("s3:GetObject", data["Action"])
        self.assertIn("s3:PutObject", data["Action"])
        self.assertIn(expected, data["Resource"])
        reads = next(entry for entry in runner if entry["Sid"] == "ListRunnerSubpaths")
        self.assertIn("iacstack-eks-e2e/*/workspace/*", reads["Condition"]["StringLike"]["s3:prefix"])
        cleanup = next(entry for entry in github if entry["Sid"] == "PurgeTestWorkspaceVersions")
        self.assertEqual(set(cleanup["Action"]), {"s3:DeleteObject", "s3:DeleteObjectVersion"})
        base = "arn:aws:s3:::private-disposable-lab/iacstack-eks-e2e/*/workspace/????????-????-????-????-????????????/"
        self.assertEqual(set(cleanup["Resource"]), {base + name for name in
                         ("validated.tgz", "planned.tgz", "sealed.tgz")})
        for entry in github:
            if "workspace/" in json.dumps(entry):
                self.assertNotIn("s3:GetObject", json.dumps(entry))
                self.assertNotIn("s3:PutObject", json.dumps(entry))
        self.assertNotIn("EKS_EBS_CSI_ROLE_ARN", self.cfg["variables"])

    def test_runner_can_read_interfaces_before_destroy_only_in_lab_region(self):
        runner = self.cfg["inline"]["runner"]["Statement"]
        read = next(entry for entry in runner if entry["Sid"] == "DescribeInterfacesBeforeDestroy")
        self.assertEqual(read["Action"], "ec2:DescribeNetworkInterfaces")
        self.assertEqual(read["Resource"], "*")
        self.assertEqual(read["Condition"]["StringEquals"]["aws:RequestedRegion"], "us-east-1")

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

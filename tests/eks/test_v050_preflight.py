"""Offline identity/profile guards: no AWS calls, credentials or dispatch."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v050_preflight", HERE / "v050/preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)
spec = importlib.util.spec_from_file_location("bootstrap_fixture", HERE / "iam/bootstrap.py")
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)

class ProfileGuards(unittest.TestCase):
    def identity(self):
        from types import SimpleNamespace
        account, actor = "123456789012", "12345"
        env = {"AWS_ACCOUNT_ID": account, "AWS_ROLE_ARN": "arn:aws:iam::" + account + ":role/iacstack-e2e-github", "GITHUB_RUN_ID": "12345678", "EKS_EXPECTED_ACTOR_ID": actor}
        args = SimpleNamespace(account=account, actor_id=actor, region="us-east-1", bucket="fixture-private", branch=["test/alpha3-eks-homologation"], runner_sa="iacstack-e2e-runner", runner_namespace_glob="iacstack-e2e-*", argo_server_sa="argo-workflows-server", argo_namespace="argo-workflows")
        trust = bootstrap.make_configuration(args)["trust"]["github"]
        caller = {"Account": account, "Arn": "arn:aws:sts::" + account + ":assumed-role/iacstack-e2e-github/eks-e2e-12345678"}
        role = {"Role": {"Arn": env["AWS_ROLE_ARN"], "MaxSessionDuration": 7200, "AssumeRolePolicyDocument": trust}}
        return caller, role, env

    def test_old_pin_is_blocked_before_subprocess_or_cloud(self):
        with patch.object(preflight.subprocess, "check_output") as command:
            with self.assertRaisesRegex(ValueError, "historical candidate"):
                preflight.source_preflight("/nonexistent", preflight.OLD_SOURCE, "a" * 40, "v050")
            command.assert_not_called()

    def test_ignored_compilable_source_is_rejected_with_identical_commit_and_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp)
            for name in preflight.ASSETS:
                file = candidate/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text("fixture")
            (candidate/".gitignore").write_text("internal/ignored.go\n")
            def git(*args):return subprocess.check_output(["git","-C",tmp,*args],text=True).strip()
            git("init","-q");git("config","user.email","fixture@example.invalid");git("config","user.name","Fixture")
            git("add",".");git("commit","-qm","frozen fixture")
            sha,tree=git("rev-parse","HEAD"),git("rev-parse","HEAD^{tree}")
            preflight.source_preflight(candidate,sha,tree,"v050")
            (candidate/"internal/ignored.go").write_text("package controller\n")
            self.assertEqual(git("status","--porcelain"),"")
            with self.assertRaisesRegex(ValueError,"ignored source/build inputs"):
                preflight.source_preflight(candidate,sha,tree,"v050")
            self.assertEqual(git("rev-parse","HEAD"),sha)
            self.assertEqual(git("rev-parse","HEAD^{tree}"),tree)
        prepare=(HERE/"prepare-test.sh").read_text()
        self.assertLess(prepare.index("preflight.py source"),prepare.index("docker buildx build"))

    def test_identity_requires_actual_caller_and_actual_trust(self):
        caller, role, env = self.identity()
        self.assertEqual(preflight.identity_preflight(caller, role, env)["actualOIDCTrust"], "VERIFIED")
        for changed in [caller | {"Account": "111111111111"}, caller | {"Arn": caller["Arn"] + "-other"}]:
            with self.assertRaises(ValueError): preflight.identity_preflight(changed, role, env)
        for claim in ["ref", "actor_id", "repository_id", "sub"]:
            changed = json.loads(json.dumps(role))
            changed["Role"]["AssumeRolePolicyDocument"]["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:" + claim] = "*"
            with self.subTest(claim=claim), self.assertRaises(ValueError):
                preflight.identity_preflight(caller, changed, env)

    def test_teardown_identity_does_not_require_an_additional_iam_read(self):
        caller, role, env = self.identity()
        result = preflight.identity_preflight(caller, {}, env | {"EKS_OPERATION":"down"})
        self.assertEqual(result["accountRoleAndSession"], "VERIFIED")
        self.assertEqual(result["actualOIDCTrust"], "NOT_RECHECKED_FOR_OWNED_TEARDOWN")
        with self.assertRaises(ValueError):
            preflight.identity_preflight(caller | {"Account":"111111111111"}, {}, env | {"EKS_OPERATION":"down"})

    def test_dispatch_guards_and_pre_aws_source_order_remain(self):
        workflow = (HERE.parents[1] / ".github/workflows/eks-homologation.yml").read_text()
        self.assertIn('python3 tests/eks/candidate.py >> "$GITHUB_ENV"', workflow)
        self.assertIn("ref: ${{ env.EKS_CANDIDATE_SHA }}", workflow)
        self.assertEqual(workflow.count("EKS_CANDIDATE_SHA:"), 1)
        self.assertNotIn(preflight.OLD_SOURCE, workflow)
        self.assertIn("if: inputs.operation != 'diagnose' && inputs.operation != 'preflight'", workflow)
        self.assertIn("EKS_QUALIFICATION_PROFILE: 'v050'", workflow)
        self.assertIn("github.ref == '" + preflight.BRANCH + "'", workflow)
        self.assertIn("timeout-minutes: 100", workflow)
        self.assertIn("role-duration-seconds: 7200", workflow)
        self.assertIn("group: iacstack-aws-e2e-single-account", workflow)
        self.assertLess(workflow.index("preflight.py source"), workflow.index("aws-actions/configure-aws-credentials@"))
        self.assertLess(workflow.index("preflight.py identity"), workflow.index("Verify the private ECR repository"))
        self.assertNotIn("options: [full, v050", workflow)
        session = (HERE / "session.sh").read_text()
        self.assertIn('--alias "$EKS_KUBE_CONTEXT"', session)
        self.assertIn('export KUBECONFIG="$EKS_TEST_OUTPUT_DIR/kubeconfig"', session)
        self.assertNotIn("iacstack-lab", session)
        prepare = (HERE / "prepare-test.sh").read_text()
        self.assertIn('for name in controller "$EKS_TEST_ENGINE"; do', prepare)
        self.assertNotIn('for name in controller terraform tofu', prepare)

if __name__ == "__main__": unittest.main()

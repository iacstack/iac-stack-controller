"""Offline structure and shell checks for the EKS migration fixture."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from assert_workflow import check_workflow

FIXTURE = Path(__file__).with_name("workflow.yaml")


class AdoptionFixtureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = {
            stage["name"]: stage
            for stage in yaml.safe_load(FIXTURE.read_text())["spec"]["templates"]
        }

    def test_plan_handoff_is_inside_approval_and_authorization(self):
        def names(template):
            return [
                item["name"]
                for group in self.templates[template]["steps"]
                for item in group
            ]
        self.assertEqual(
            names("review"),
            ["seal-plan-bundle", "mark-waiting", "approval-request", "approval",
             "approval-rejected", "apply-approved"],
        )
        self.assertEqual(
            names("apply-approved"), ["verify-plan-bundle", "authorize", "apply"]
        )
        row = self.templates["review"]["steps"][-1][0]
        self.assertEqual(row["when"], "{{steps.approval.outputs.parameters.approval}} == Approve")

    def test_workflow_evidence_requires_authorization_before_apply(self):
        stages = ("plan", "seal-plan-bundle", "approval", "verify-plan-bundle",
                  "authorize", "apply")
        nodes = {
            name: {"displayName": name, "phase": "Succeeded",
                   "startedAt": f"2026-11-01T00:00:{i * 2:02d}Z",
                   "finishedAt": f"2026-11-01T00:00:{i * 2 + 1:02d}Z"}
            for i, name in enumerate(stages)
        }
        document = {"status": {"phase": "Succeeded", "nodes": nodes}}
        check_workflow(document, "approve")
        nodes["apply"]["startedAt"] = nodes["approval"]["startedAt"]
        with self.assertRaisesRegex(AssertionError, "out of order"):
            check_workflow(document, "approve")

    def test_bundle_rejects_modified_plan_and_modified_lockfile(self):
        stage = self.templates["check-plan-bundle"]["container"]["args"][0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "plan").write_text("saved binary plan")
            (root / ".terraform.lock.hcl").write_text("provider lock")
            (root / "source").mkdir()
            subprocess.run(["git", "init", "-q", str(root / "source")], check=True)
            subprocess.run(
                ["git", "-C", str(root / "source"), "-c", "user.name=Fixture",
                 "-c", "user.email=fixture@example.invalid", "commit", "-q",
                 "--allow-empty", "-m", "fixture"],
                check=True,
            )
            reference = subprocess.check_output(
                ["git", "-C", str(root / "source"), "rev-parse", "HEAD"], text=True,
            ).strip()
            stage = stage.replace(
                "source /lab/scripts/helpers/execution-context.sh",
                '''source_dir="$TEST_ROOT/source"
work_module_dir="$TEST_ROOT"
plan="$TEST_ROOT/plan"
plan_token() { sha256sum "$plan" | cut -d ' ' -f1; }
''',
            ).replace("/workspace/adoption-plan.sha256", "$TEST_ROOT/adoption-plan.sha256")
            initial_id = subprocess.check_output(["sha256sum", root / "plan"], text=True).split()[0]
            env = os.environ | {
                "TEST_ROOT": tmp, "reference": reference, "PLAN_ID": initial_id,
            }

            def run(mode):
                return subprocess.run(
                    ["bash", "-c", stage], env=env | {"BUNDLE_MODE": mode},
                    capture_output=True, text=True,
                )

            self.assertEqual(run("seal").returncode, 0)
            self.assertEqual(run("verify").returncode, 0)
            (root / ".terraform.lock.hcl").write_text("different provider lock")
            self.assertNotEqual(run("verify").returncode, 0)
            (root / ".terraform.lock.hcl").write_text("provider lock")
            (root / "plan").write_text("tampered plan")
            self.assertNotEqual(run("verify").returncode, 0)


if __name__ == "__main__":
    unittest.main()

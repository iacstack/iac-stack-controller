"""Prove the EKS workspace adapter keeps transport separate from review."""
import unittest
from pathlib import Path

import yaml
from workspace_s3 import convert

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = "iacstack-eks-e2e/alpha3-fixture"


class WorkspaceStorage(unittest.TestCase):
    def fixture(self, name):
        path = ROOT / "examples" / "composable-pipeline" / name / "workflow.yaml"
        if name == "adoption":
            path = HERE / "adoption" / "workflow.yaml"
        return yaml.safe_load(path.read_text())

    def test_five_workflows_use_s3_for_cross_pod_state(self):
        for name in ("direct", "manual", "opa", "checkov", "combined"):
            with self.subTest(name):
                obj = convert(self.fixture(name), "example-private-bucket", "us-east-1", PREFIX)
                spec = obj["spec"]
                nodes = {t["name"]: t for t in spec["templates"]}
                self.assertNotIn("volumeClaimTemplates", spec)
                self.assertNotIn("volumeClaimGC", spec)
                self.assertIn({"name": "workspace", "emptyDir": {}}, spec["volumes"])
                validated = nodes["validate"]["outputs"]["artifacts"][-1]
                planned = nodes["plan"]["outputs"]["artifacts"][-1]
                self.assertEqual(validated, nodes["plan"]["inputs"]["artifacts"][-1])
                self.assertEqual(planned, nodes["apply"]["inputs"]["artifacts"][-1])
                self.assertEqual(planned["s3"]["key"], PREFIX + "/workspace/{{workflow.uid}}/planned.tgz")
                self.assertTrue(planned["s3"]["useSDKCreds"])
                for policy in ("opa", "checkov"):
                    if policy in nodes:
                        self.assertEqual(planned, nodes[policy]["inputs"]["artifacts"][-1])
                self.assertEqual(self.fixture(name)["spec"]["volumeClaimTemplates"][0]["metadata"]["name"], "workspace")

    def test_adoption_verify_and_apply_use_the_sealed_bundle(self):
        obj = convert(self.fixture("adoption"), "example-private-bucket", "us-east-1", PREFIX)
        nodes = {t["name"]: t for t in obj["spec"]["templates"]}
        sealed = nodes["seal-workspace"]["outputs"]["artifacts"][-1]
        self.assertEqual(sealed, nodes["check-plan-bundle"]["inputs"]["artifacts"][-1])
        self.assertEqual(sealed, nodes["apply"]["inputs"]["artifacts"][-1])
        self.assertTrue(sealed["s3"]["key"].endswith("/sealed.tgz"))

    def test_unknown_workspace_configuration_fails_closed(self):
        obj = self.fixture("direct")
        obj["spec"]["volumeClaimTemplates"][0]["metadata"]["name"] = "something-else"
        with self.assertRaises(ValueError):
            convert(obj, "example-private-bucket", "us-east-1", PREFIX)


if __name__ == "__main__":
    unittest.main()

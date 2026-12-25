"""Public example wiring. Real approval and cloud IAM require a fresh cluster."""
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2] / "website/static/examples"


class ManualAdoption(unittest.TestCase):
    def test_alias_and_gate_share_the_managed_contract(self):
        for lab, values, name in (
            ("eks-lab", "controller-values.yaml", "manual-aws-sg"),
            ("kind-lab", "quickstart-values.yaml", "manual-lab"),
        ):
            with self.subTest(lab=lab):
                folder = ROOT / lab
                aliases = yaml.safe_load((folder / values).read_text())["workflows"]
                alias = next(item for item in aliases if item["name"] == name)
                for feature in ("authorization", "controllerClaim", "reviewDigest"):
                    self.assertIs(alias["contract"][feature], True)
                docs = yaml.safe_load_all((folder / "quickstart-manual.yaml").read_text())
                flow, = (doc for doc in docs if doc["kind"] == "WorkflowTemplate")
                self.assertEqual(alias["templateRef"]["name"], flow["metadata"]["name"])
                self.assertEqual(alias["serviceAccountName"], flow["spec"]["serviceAccountName"])
                outputs = {param["globalName"] for step in flow["spec"]["templates"]
                           for param in step.get("outputs", {}).get("parameters", [])
                           if "globalName" in param}
                self.assertIn(alias["parameters"]["output"]["approvalRequest"], outputs)

    def test_current_runner_examples_match_chart_version(self):
        chart = ROOT.parents[2] / "charts/iacstack-controller/Chart.yaml"
        version = str(yaml.safe_load(chart.read_text())["appVersion"]).lstrip("v")
        import re
        for path in ROOT.rglob("*.yaml"):
            for tag in re.findall(r"ghcr.io/iacstack/iacstack-runner-(?:terraform|opentofu):v([^\s]+)", path.read_text(encoding="utf-8")):
                self.assertEqual(tag, version, str(path))

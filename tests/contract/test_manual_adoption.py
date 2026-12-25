"""Public example wiring. Real approval and cloud IAM require a fresh cluster."""
from pathlib import Path
import re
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
                self.assertLessEqual(set(alias["parameters"]["output"].values()), outputs)
                templates = {t["name"]: t for t in flow["spec"]["templates"]}
                pipeline = templates[flow["spec"]["entrypoint"]]
                change = next(s for group in pipeline["steps"] for s in group if s["name"] == "change")
                self.assertEqual(change["when"], "{{steps.plan.outputs.parameters.plan-action}} == apply")
                self.assertIn("iacstack result --outcome NoChanges", templates["plan"]["container"]["args"][0])

                steps = [s for group in templates[change["template"]]["steps"] for s in group]
                review, gate, authorize, apply = steps
                self.assertEqual(review["name"], "review")
                self.assertEqual(gate["arguments"]["parameters"], [{
                    "name": "iacstack-approval-request", "value": "{{steps.review.outputs.parameters.envelope}}"
                }])
                decision, = templates[gate["template"]]["outputs"]["parameters"]
                self.assertEqual(decision["name"], "approval")
                self.assertEqual(decision["valueFrom"], {"supplied": {}, "default": "Reject"})
                self.assertEqual(authorize["template"], "authorize")
                self.assertEqual(apply["when"], "{{steps.manual-approval.outputs.parameters.approval}} == Approve")
                self.assertEqual(apply["arguments"]["parameters"], [
                    {"name": "token", "value": "{{inputs.parameters.token}}"}
                ])
                script = templates[apply["template"]]["container"]["args"][0]
                claim = script.index('iacstack authorization claim --token "$TOKEN"')
                self.assertRegex(script[:claim], r'\[\[ "\$\((plan_)?token\)" == "\$TOKEN" \]\]')
                self.assertIn(" apply -input=false", script[claim:])
                self.assertIn("iacstack result --outcome Verified", script[claim:])

    def test_runner_claim_permissions(self):
        for relative in ("consumer/workflow.yaml", "kind-lab/quickstart-manual.yaml", "eks-lab/runner-rbac.yaml"):
            with self.subTest(path=relative):
                docs = list(yaml.safe_load_all((ROOT / relative).read_text(encoding="utf-8")))
                roles = {d["metadata"]["name"]: d for d in docs if d["kind"] == "Role"}
                claims = [r for r in roles.values() if r["metadata"]["namespace"] == "platform-system"]
                self.assertTrue(claims)
                for role in claims:
                    read, create = role["rules"]
                    self.assertEqual(read["resources"], ["iacstacks"])
                    self.assertEqual(read["verbs"], ["get"])
                    self.assertTrue(read["resourceNames"])
                    self.assertEqual(create, {
                        "apiGroups": ["iacstack.io"], "resources": ["iacstackclaims"], "verbs": ["create"]
                    })
                for binding in (d for d in docs if d["kind"] == "RoleBinding"):
                    role = roles[binding["roleRef"]["name"]]
                    self.assertEqual(role["metadata"]["namespace"], binding["metadata"]["namespace"])

    def test_current_runner_examples_match_chart_version(self):
        chart = ROOT.parents[2] / "charts/iacstack-controller/Chart.yaml"
        version = str(yaml.safe_load(chart.read_text())["appVersion"]).lstrip("v")
        for path in ROOT.rglob("*.yaml"):
            for tag in re.findall(r"ghcr.io/iacstack/iacstack-runner-(?:terraform|opentofu):v([^\s]+)", path.read_text(encoding="utf-8")):
                self.assertEqual(tag, version, str(path))

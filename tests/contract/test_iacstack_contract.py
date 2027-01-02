#!/usr/bin/env python3
"""Verifica o contrato v1beta1 e o transporte da pipeline."""

import importlib.util
import tempfile
from pathlib import Path
import unittest

import yaml
from jsonschema import Draft7Validator, ValidationError

ROOT = Path(__file__).resolve().parents[2]
CRD = ROOT / "config/crd/iacstack.yaml"
CONTROLLER = ROOT / "config/controller"
PIPELINE = ROOT / "tests/e2e/fixtures/governed"


class IaCStackContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        crd = yaml.safe_load(CRD.read_text(encoding="utf-8"))
        cls.schema = next(v for v in crd["spec"]["versions"] if v["name"] == "v1beta1" and v["served"] and v["storage"])["schema"]["openAPIV3Schema"]
        Draft7Validator.check_schema(cls.schema)
        spec = cls.schema["properties"]["spec"]
        for fields in (spec, spec["properties"]["sourceRef"], spec["properties"]["lifecycle"]):
            fields["additionalProperties"] = False
        cls.validator = Draft7Validator(cls.schema)

    @staticmethod
    def example(**changes):
        spec = {"sourceRef": {"repository": "https://example.org/stacks.git", "path": "stacks/network"}}
        spec.update(changes)
        return {"spec": spec}

    def test_native_plan_log_redacts_copies_of_sensitive_values(self):
        spec = importlib.util.spec_from_file_location("redact_plan_log", PIPELINE / "redact-plan-log.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        native = ('  ~ label = "antes" -> "depois"\n'
                  '  ~ output = "credencial-ficticia" -> (known after apply)\n'
                  '  ~ document = <<-EOT\n      primeira linha\n      segunda linha\n    EOT\n')
        plan = {"resource_changes": [{"change": {
            "before": {"nested": ["credencial-ficticia"], "text": "primeira linha\nsegunda linha"},
            "before_sensitive": {"nested": [True], "text": True},
        }}]}
        public = module.redact(native, plan)
        self.assertIn('  ~ label = "antes" -> "depois"', public)
        self.assertIn("~ output = (sensitive value) -> (known after apply)", public)
        self.assertNotIn("credencial-ficticia", public)
        self.assertNotIn("segunda linha", public)
        self.assertEqual(module.redact(native, {}), native)

    def test_workspace_integrity(self):
        spec = importlib.util.spec_from_file_location("workspace_integrity", PIPELINE / "workspace-integrity.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            root = workspace / "source" / "stack"
            root.mkdir(parents=True)
            for name in ("main.tf", ".terraform.lock.hcl"):
                (root / name).write_text("original")
            for name in ("plan.bin", "variables.tfvars.json", "plan.json", "policy-context.json"):
                (workspace / name).write_text("original")
            args = (workspace, "stack", "a" * 40, "b" * 64, "c" * 64)
            original = module.manifest(*args)
            for path in (root / "main.tf", root / ".terraform.lock.hcl", workspace / "variables.tfvars.json", workspace / "plan.bin"):
                path.write_text("changed")
                self.assertNotEqual(original, module.manifest(*args))
                path.write_text("original")
            self.assertEqual(original, module.manifest(*args))
            (root / "unexpected.tf").write_text("extra")
            self.assertNotEqual(original, module.manifest(*args))
            (root / "unexpected.tf").unlink()
            (root / "link").symlink_to("/tmp")
            with self.assertRaises(ValueError):
                module.manifest(*args)

    def test_optional_inputs_and_lifecycle_defaults(self):
        self.validator.validate(self.example())
        self.validator.validate(self.example(inputs={"anything": "any value"}))
        self.validator.validate(self.example(inputs={"scope": ["one", {"n": 0, "enabled": False}]}))
        self.validator.validate(self.example(workflowRef={"name": "custom-workflow"}))
        self.validator.validate(self.example(sourceRef={
            "repository": "opaque-repository", "path": "stacks/network", "version": "v1.2.3",
        }))
        properties = self.schema["properties"]["spec"]["properties"]
        self.assertEqual(properties["sourceRef"]["properties"]["version"]["default"], "latest")
        self.assertFalse(properties["lifecycle"]["properties"]["destroy"]["default"])
        self.assertEqual(properties["lifecycle"]["properties"]["deletionPolicy"]["default"], "Retain")

    def test_previous_fields_and_invalid_types_are_rejected(self):
        for request in (
            {"spec": {}},
            self.example(sourceRef={"name": "foundation-stacks", "path": "a"}),
            self.example(sourceRef={"repository": "repo", "path": "a", "name": "old"}),
            self.example(sourceRef={"repository": "repo", "path": "/absolute"}),
            self.example(inputs=["one","two"]),
            self.example(context={"scope": "old"}),
            self.example(workflowRef={"name": "../custom"}),
            self.example(workflowRef={}),
            self.example(target={"entity": "entity-a", "environment": "uat"}),
            self.example(configuration={"version": "latest"}),
            self.example(timeout={"apply": "15m"}),
            self.example(healthChecks=[]),
            self.example(module={"name": "old"}),
            self.example(reconciliation={"driftCheckInterval": "garbage"}),
            self.example(lifecycle={"destroy": "true"}),
            self.example(lifecycle={"deletionPolicy": "Delete"}),
            self.example(lifecycle={"destroyResourcesOnDeletion": True}),
            self.example(reconciliation={"retryPolicy": {"strategy": "Always"}}),
        ):
            with self.subTest(request=request), self.assertRaises(ValidationError):
                self.validator.validate(request)

    def test_controls_and_workflow_contract(self):
        self.validator.validate(self.example(
            dependsOn=[{"name": "network-uat"}], suspend=True,
            reconciliation={"driftCheckInterval": "6h", "retryPolicy": {
                "strategy": "ExponentialBackoff", "interval": "5m", "maxInterval": "1h",
            }},
            lifecycle={"destroy": False, "deletionPolicy": "Destroy"},
        ))
        template = yaml.safe_load((PIPELINE / "workflowtemplate.yaml").read_text(encoding="utf-8"))
        config = yaml.safe_load((CONTROLLER / "controller-config.yaml").read_text(encoding="utf-8"))
        transport = next(w["parameters"] for w in config["workflows"] if w["name"] == config["defaultWorkflow"])
        inputs = {p["name"] for p in template["spec"]["arguments"]["parameters"]}
        self.assertEqual(inputs, {transport["input"]["intent"]})
        templates = {item["name"]: item for item in template["spec"]["templates"]}
        steps = lambda name: [item["name"] for group in templates[name]["steps"] for item in group]
        self.assertEqual(steps("reconcile"), ["resolve", "prepare", "execute", "cleanup"])
        self.assertEqual(steps("execute"), ["init", "validate", "plan", "opa", "decision",
                                            "approval", "authorize", "apply", "verify"])
        outputs = {p["globalName"] for t in templates.values()
                   for p in t.get("outputs", {}).get("parameters", []) if "globalName" in p}
        self.assertTrue(set(transport["output"].values()).issubset(outputs))
        self.assertEqual(templates["opa"]["container"]["command"], ["/opa"])
        self.assertNotIn("volumes", templates["resolve"])
        self.assertEqual(template["spec"]["artifactRepositoryRef"]["configMap"], "iacstack-artifact-repository")
        self.assertFalse(any("persistentVolumeClaim" in volume for volume in template["spec"]["volumes"]))
        for name in ("prepare", "init", "plan", "apply"):
            artifact = templates[name]["outputs"]["artifacts"][0]
            self.assertIn("{{workflow.uid}}", artifact["s3"]["key"])
        self.assertEqual(templates["opa"]["inputs"]["artifacts"][0]["name"], "policy-input")
        self.assertEqual(templates["approval"]["suspend"]["duration"], "24h")
        approval = next(step for group in templates["execute"]["steps"] for step in group
                        if step["name"] == "approval")
        self.assertNotIn("arguments", approval)
        self.assertNotIn("workflows.argoproj.io/display-name", templates["approval"].get("annotations", {}))
        self.assertIn({"name": "plan-summary", "globalName": "plan-summary",
                       "valueFrom": {"path": "/tmp/plan-summary"}},
                      templates["plan"]["outputs"]["parameters"])
        self.assertEqual(templates["approval"]["inputs"]["parameters"], [
            {"name": "approval", "default": "Reject", "enum": ["Reject", "Approve"],
             "description": "{{workflow.outputs.parameters.plan-summary}}. Open the **plan** node and read its logs or the **plan-review** artifact before deciding. Replacements are counted separately."},
        ])
        self.assertEqual(templates["approval"]["outputs"]["parameters"], [
            {"name": "approval", "valueFrom": {"supplied": {}, "default": "Reject"}},
        ])
        authorize = next(step for group in templates["execute"]["steps"] for step in group
                         if step["name"] == "authorize")
        arguments = {p["name"]: p["value"] for p in authorize["arguments"]["parameters"]}
        self.assertEqual(set(arguments), {"decision", "plan-hash", "approval"})
        self.assertEqual(arguments["plan-hash"], "{{steps.plan.outputs.parameters.plan-hash}}")
        self.assertIn("steps.approval.outputs.parameters.approval", arguments["approval"])
        self.assertIn("plan-hash", {p["name"] for p in templates["plan"]["outputs"]["parameters"]})
        review = next(artifact for artifact in templates["plan"]["outputs"]["artifacts"]
                      if artifact["name"] == "plan-review")
        self.assertEqual(review["archive"], {"none": {}})
        self.assertTrue(review["path"].endswith("/plan-review.txt"))
        self.assertIn("drift-detected", {p["name"] for p in templates["plan"]["outputs"]["parameters"]})
        self.assertIn("manifest-hash", {p["name"] for p in templates["apply"]["inputs"]["parameters"]})
        self.assertNotIn("bridge", templates)
        self.assertNotIn("bridge-needed", {p["name"] for p in templates["decision"]["outputs"]["parameters"]})
        script = (PIPELINE / "pipeline.sh").read_text(encoding="utf-8")
        self.assertNotIn("publish_bridge", script)
        self.assertNotIn("bridge_parameters", script)
        cleanup_step = template["spec"]["templates"][0]["steps"][-1][0]
        self.assertEqual(cleanup_step["continueOn"], {"failed": True, "error": True})
        self.assertEqual(templates["cleanup"]["container"]["args"], ["cleanup"])
        confirmed = {p.get("globalName") for p in templates["prepare"]["outputs"]["parameters"]}
        binding_output = transport["output"].get("executionBinding", transport["output"].get("resolvedSource"))
        self.assertIsInstance(binding_output, str)
        self.assertIn(binding_output, confirmed)
        for name in ["resolve", "prepare", "init", "validate", "plan", "apply", "verify", "cleanup"]:
            self.assertEqual(templates[name]["container"]["image"], "iacstack-runner:local")


if __name__ == "__main__":
    unittest.main()

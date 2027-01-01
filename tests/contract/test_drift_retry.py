"""Additive API contract for retry, temporal evidence and the claim handshake."""

from pathlib import Path
import unittest

from jsonschema import Draft7Validator, FormatChecker
import yaml


ROOT = Path(__file__).resolve().parents[2]


class DriftContract(unittest.TestCase):
    def schema(self, filename):
        source = (ROOT / "config/crd" / filename).read_bytes()
        self.assertEqual(source, (ROOT / "charts/iacstack-controller/crds" / filename).read_bytes())
        spec = yaml.safe_load(source)["spec"]
        self.assertEqual(spec["scope"], "Namespaced")
        version = next(v for v in spec["versions"] if v["name"] == "v1beta1" and v["served"] and v["storage"])
        self.assertEqual(version["subresources"], {"status": {}})
        return version["schema"]["openAPIV3Schema"]["properties"]

    def test_claim_and_retry(self):
        for file in ("retry-request.yaml", "claim.yaml"):
            spec = self.schema(file)["spec"]
            self.assertIn("self == oldSelf", [item["rule"] for item in spec["x-kubernetes-validations"]])
            self.assertTrue({"workflowUID", "intentHash", "stackRef"} <= set(spec["required"]))
            self.assertTrue({"generation", "uid", "revisionAnnotation"} <= set(
                spec["properties"]["stackRef"]["required"]))

    def test_read_only_check(self):
        schema = self.schema("check-request.yaml")["spec"]
        self.assertEqual(schema["x-kubernetes-validations"][0]["rule"], "self == oldSelf")
        voter = Draft7Validator(schema)
        valid = dict(operation="Check", alias="isolated", integrationHash="f"*64, intentHash="a"*64,
                     stackRef=dict(name="consumer", uid="uid", generation=3, revisionAnnotation="pinned"))
        voter.validate(valid)
        self.assertFalse(voter.is_valid(dict(valid, operation="Apply")))
        self.assertFalse(voter.is_valid(dict(valid, upstream={"name": "source"})))
        self.assertFalse(voter.is_valid(dict(valid, stackRef={"name": "consumer"})))
        stack = self.schema("iacstack.yaml")
        edge = stack["spec"]["properties"]["dependsOn"]["items"]
        self.assertTrue(Draft7Validator(edge).is_valid({"name": "parent", "checkOnOutputChange": True}))
        self.assertFalse(Draft7Validator(edge).is_valid({"name": "parent", "checkOnOutputChange": "false"}))
        self.assertTrue({"outputEvidence", "capabilities", "check"} <= set(stack["status"]["properties"]))

    def test_execution_projection(self):
        execution = self.schema("iacstack.yaml")["status"]["properties"]["execution"]
        validator = Draft7Validator(execution, format_checker=FormatChecker())
        validator.validate({})
        validator.validate({"retryEligible": True})
        validator.validate({"retryBlockedReason": "EvidenceUnavailable"})
        validator.validate({"retryEligible": False, "retryBlockedReason": "NotTechnicalFailure",
                            "nextAllowedWindow": "2026-03-09T06:00:00Z"})
        self.assertFalse(validator.is_valid({"retryEligible": "true"}))
        self.assertFalse(validator.is_valid({"nextAllowedWindow": "tomorrow"}))
        self.assertFalse(validator.is_valid({"nextAllowedWindow": "2026-03-09T06:00:00-03:00"}))


if __name__ == "__main__":
    unittest.main()

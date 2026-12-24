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
        version = spec["versions"][0]
        self.assertEqual(version["subresources"], {"status": {}})
        return version["schema"]["openAPIV3Schema"]["properties"]

    def test_claim_and_retry(self):
        for file in ("retry-request.yaml", "claim.yaml"):
            spec = self.schema(file)["spec"]
            self.assertIn("self == oldSelf", [item["rule"] for item in spec["x-kubernetes-validations"]])
            self.assertTrue({"workflowUID", "intentHash", "stackRef"} <= set(spec["required"]))
            self.assertTrue({"generation", "uid", "revisionAnnotation"} <= set(
                spec["properties"]["stackRef"]["required"]))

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

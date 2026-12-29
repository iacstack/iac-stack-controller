"""Check the exact Argo command and preserve the stock lab arguments."""
import importlib.util
from pathlib import Path
import unittest

import yaml

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("adoption", HERE / "adoption/qualify.py")
adoption = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adoption)


class ReferenceSteps(unittest.TestCase):
    def test_pvc_template(self):
        def steps(data):
            workflow, = [x for x in yaml.safe_load_all(data) if x and x["kind"] == "WorkflowTemplate"]
            return {t["name"]: t["container"] for t in workflow["spec"]["templates"] if "container" in t}

        original = steps((adoption.LAB / "opa-pvc.yaml").read_text())
        actual = steps(adoption.runner_template("fixture"))
        self.assertEqual(actual.keys(), original.keys())
        for name, container in original.items():
            expected = container["command"]
            if name in ("plan", "apply"):
                expected = ["bash", "-ec", (HERE / "prepare-step.sh").read_text(), "--", *expected[1:]]
                self.assertEqual(actual[name]["image"], "adoption-runner:fixture")
            self.assertEqual(actual[name]["command"], expected)
            self.assertEqual(actual[name]["args"], container["args"])
            self.assertEqual(actual[name].get("env"), container.get("env"))

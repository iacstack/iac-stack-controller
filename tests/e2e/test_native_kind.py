"""Offline checks of the shared inventory, safety guards and runner overlay."""

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from parity import suite


class KindProfiles(unittest.TestCase):
    def test_inventory(self):
        engines = {}
        for name in ("argo", "tekton"):
            result = subprocess.run(
                [sys.executable, "-B", suite.__file__, "inventory", "--execution-engine", name],
                text=True,
                capture_output=True,
                check=True,
            )
            engines[name] = json.loads(result.stdout)
        self.assertEqual(len(engines["argo"]), 21)
        self.assertEqual(engines["argo"], list(suite.SCENARIOS))
        self.assertEqual(engines["tekton"][:21], engines["argo"])
        self.assertEqual(engines["tekton"][-1], "helm-uninstall")
        self.assertEqual(len(engines["tekton"]), len(set(engines["tekton"])))
        # Read dispatch registration without a cluster or local fixture state.
        code = ast.parse((HERE / "parity/lab.py").read_text())
        keys = {
            item.value
            for node in ast.walk(code)
            if isinstance(node, ast.Dict)
            for item in node.keys
            if isinstance(item, ast.Constant)
        }
        self.assertFalse(set(engines["tekton"]) - keys - {"deny", "decline", "expire", "cancel", "tamper"})

    def test_benchmark_boundaries(self):
        for args in [
            ("tekton", "--count", "99"),
            ("tekton", "--engine", "terraform"),
            ("argo", "--count", "101"),
            ("argo", "--count", "1"),
            ("argo", "--waiting", "31"),
            ("argo", "--in-flight", "10"),
        ]:
            result = subprocess.run(
                [sys.executable, "-B", suite.__file__, "benchmark", "--execution-engine", *args],
                text=True,
                capture_output=True,
                env=os.environ | {"PATH": ""},
            )
            self.assertEqual(result.returncode, 2, result.stderr)

    def test_only_manual_ci(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/kind-parity.yml").read_text())
        self.assertEqual(set(workflow.get("on", workflow.get(True))), {"workflow_dispatch"})
        self.assertEqual(workflow["permissions"], {"contents": "read"})

    def test_overlay_matches_frozen_runner(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(ROOT / "examples/composable-pipeline/scripts", Path(d) / "scripts")
            shutil.copy(ROOT / "examples/tekton/execute.py", d)
            subprocess.run([sys.executable, "-B", HERE / "parity/overlay.py"], cwd=d, check=True)
            adapted = (Path(d) / "execute.py").read_text()
            compile(adapted, "execute.py", "exec")
            self.assertIn("require(plan_id() == token)", adapted)
            apply = (Path(d) / "scripts/apply.sh").read_text()
            self.assertLess(apply.index("hold preclaim"), apply.index("iacstack authorization claim"))
            self.assertLess(apply.index("iacstack authorization claim"), apply.index("hold claimed"))
            self.assertLess(apply.index("hold claimed"), apply.index('"$IAC_ENGINE" apply'))
            if shutil.which("bash") and os.name == "posix":
                for script in [*Path(d).rglob("*.sh"), *(HERE / "parity").glob("*.sh")]:
                    subprocess.run(["bash", "-n", script], check=True)

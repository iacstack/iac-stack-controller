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
from parity import roles, suite
from adoption.typed import smoke


class KindProfiles(unittest.TestCase):
    def test_tekton_single_plan_and_canonical_child(self):
        template, _ = smoke.prepare("tekton", "local:smoke", "")
        task, = template["spec"]["tasks"]
        self.assertEqual(task["name"], "preview")
        self.assertEqual(roles.named(task["params"])[roles.ROLE], "v1.plan")
        self.assertEqual({r["name"] for r in task["taskSpec"]["results"]}, {"signal", "decision", "plan-id"})
        self.assertIn(dict(name=roles.ROLE, type="string"), task["taskSpec"]["params"])

    def test_role_fixture_routes(self):
        for case in roles.CASES:
            with self.subTest(case=case):
                graph = roles.pipeline(case, "smoke", "local:runner")["spec"]
                self.assertEqual(graph, yaml.safe_load(yaml.safe_dump(graph)))
                tasks = {t["name"]: t for t in graph["tasks"]}
                for name, task in tasks.items():
                    markers = [p["value"] for p in task.get("params", []) if p["name"] == roles.ROLE]
                    expected = ["v1." + roles.PRODUCERS[name]] if name in roles.PRODUCERS else []
                    self.assertEqual(markers, expected)
                    for dep in task.get("runAfter", []):
                        self.assertIn(dep, tasks)
                for task in [*graph["tasks"], *graph["finally"]]:
                    for step in task.get("taskSpec", {}).get("steps", []):
                        compile(step["command"][3], "role-step", "exec")
                writer = tasks["write"]["taskSpec"]["steps"][-1]["command"][3]
                self.assertLess(writer.index('"authorization", "claim"'), writer.index("receipt.write_bytes"))
                self.assertLess(writer.index("receipt.write_bytes"), writer.index("effect = dict"))
                if case == "skipped-gate":
                    self.assertEqual(tasks["review"]["when"][0]["values"], ["Allow"])
                    self.assertEqual(tasks["write"]["runAfter"], ["review"])
                if case in ("direct", "missing-gate"):
                    self.assertNotIn("review", tasks)

    def test_role_composition_keeps_single_opa_and_verified_mutator(self):
        spec = roles.example("terraform.yaml")["spec"]
        roles.compose(spec, "local:runner")
        by_name = {t["name"]: t for t in spec["tasks"]}
        self.assertEqual([t["name"] for t in spec["finally"]], ["notify"])
        published = roles.named(by_name["publish"]["params"])
        for helper in ("scan", "count"):
            self.assertEqual(by_name[helper]["runAfter"], ["save-plan"])
            self.assertEqual(published[helper], "$(tasks." + helper + ".results.evidence)")
        self.assertEqual(by_name["inspect-target"]["runAfter"], ["review"])
        self.assertEqual(by_name["write"]["runAfter"], ["inspect-target"])
        self.assertEqual([s["name"] for s in by_name["write"]["taskSpec"]["steps"]], ["main", "verify-target"])
        marked = {t["name"]: p["value"] for t in spec["tasks"] + spec["finally"]
                  for p in t.get("params", []) if p["name"] == roles.ROLE}
        self.assertEqual(marked, {"publish": "v1.plan", "review": "v1.approval", "write": "v1.apply"})
        for program in (roles.VERIFY, roles.ANALYZE, roles.BEFORE_APPLY):
            compile(program, "role-helper", "exec")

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
            self.assertLess(adapted.index('require(os.environ["PARITY_SCAN"]'), adapted.index('/runner/scripts/opa.sh'))
            self.assertLess(adapted.index('require(os.environ["PARITY_COUNT"]'), adapted.index('/runner/scripts/opa.sh'))
            apply = (Path(d) / "scripts/apply.sh").read_text()
            self.assertLess(apply.index("hold preclaim"), apply.index("iacstack authorization claim"))
            self.assertLess(apply.index("iacstack authorization claim"), apply.index("hold claimed"))
            self.assertLess(apply.index("hold claimed"), apply.index('"$IAC_ENGINE" apply'))
            if shutil.which("bash") and os.name == "posix":
                for script in [*Path(d).rglob("*.sh"), *(HERE / "parity").glob("*.sh")]:
                    subprocess.run(["bash", "-n", script], check=True)

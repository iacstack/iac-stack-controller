#!/usr/bin/env python3
"""Real Helm rendering and offline guards for governance registration lifetime."""
import ast
import copy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import ondemand_governance as governance


def base_config():
    return yaml.safe_load((ROOT / "config/controller/controller-config.yaml").read_text())


class GovernanceBootstrap(unittest.TestCase):
    def render(self, config):
        helm = shutil.which("helm") or str(Path.home() / ".local/bin/helm")
        self.assertTrue(Path(helm).is_file(), "Real Helm is required for this regression")
        with tempfile.TemporaryDirectory() as directory:
            values = Path(directory) / "values.yaml"
            values.write_text(yaml.safe_dump(config))
            rendered = subprocess.check_output([helm, "template", "iacstack-controller",
                str(ROOT / "charts/iacstack-controller"), "--namespace", "platform-system",
                "--values", str(values)], text=True)
        objects = [item for item in yaml.safe_load_all(rendered) if item]
        configmap = next(item for item in objects if item["kind"] == "ConfigMap"
                         and "controller-config.yaml" in item.get("data", {}))
        return configmap, yaml.safe_load(configmap["data"]["controller-config.yaml"])

    def test_initial_values_own_immutable_config_and_keep_alias_across_upgrade_rollback(self):
        original = base_config()
        initial = governance.register_workflow(original)
        self.assertEqual(original, base_config())
        self.assertEqual(initial["workflows"][:-1], original["workflows"])
        self.assertEqual(initial["controller"], original["controller"])
        self.assertEqual(initial["defaultWorkflow"], original["defaultWorkflow"])
        baseline_cm, baseline = self.render(original)
        self.assertTrue(baseline_cm["immutable"])
        self.assertNotIn(governance.ALIAS, [item["name"] for item in baseline["workflows"]])
        before_cm, before = self.render(initial)
        upgraded = copy.deepcopy(initial)
        upgraded["controller"]["workers"] = 3
        upgraded_cm, upgrade = self.render(upgraded)
        rollback_cm, rollback = self.render(initial)
        for cm, config in ((before_cm, before), (upgraded_cm, upgrade), (rollback_cm, rollback)):
            self.assertTrue(cm["immutable"])
            aliases = [item for item in config["workflows"] if item["name"] == governance.ALIAS]
            self.assertEqual(aliases, [governance.workflow_registration(config)])
        self.assertNotEqual(before_cm["metadata"]["name"], upgraded_cm["metadata"]["name"])
        self.assertEqual(before_cm["metadata"]["name"], rollback_cm["metadata"]["name"])

    def test_actual_setup_condition_changes_only_selections_including_governance(self):
        tree = ast.parse((HERE / "run.py").read_text())
        lab = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Lab")
        setup = next(node for node in lab.body if isinstance(node, ast.FunctionDef) and node.name == "setup")
        conditional = next(node for node in setup.body if isinstance(node, ast.If)
                           and "register_workflow" in ast.unparse(node))
        block = ast.Module(body=[conditional], type_ignores=[])
        for scenarios, selected in ((None, True), (["ondemand-governance"], True),
                                    (["quickstart", "ondemand-governance"], True),
                                    (["quickstart"], False), (["governed", "approvals"], False)):
            with self.subTest(scenarios=scenarios):
                original = base_config()
                scope = {"self": SimpleNamespace(args=SimpleNamespace(scenario=scenarios)), "config": original}
                exec(compile(block, str(HERE / "run.py"), "exec"), scope)
                self.assertEqual(original, base_config())
                if selected:
                    self.assertEqual(scope["config"], governance.register_workflow(original))
                else:
                    self.assertIs(scope["config"], original)

    def prefix(self, source):
        tree = ast.parse(source)
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_run")
        end = next(index for index, node in enumerate(function.body) if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "reviewer" for target in node.targets))
        return ast.Module(body=function.body[:end], type_ignores=[])

    def fake_lab(self, config):
        original = yaml.safe_load((HERE / "fixtures/governed/workflowtemplate.yaml").read_text())
        applied = []
        class Lab:
            def chart_config(self):
                return "immutable-controller-config"
            def get(self, namespace, kind, name):
                if kind == "workflowtemplate":
                    return copy.deepcopy(original)
                return {"metadata": {"name": self.chart_config()}, "immutable": True,
                        "data": {"controller-config.yaml": yaml.safe_dump(config)}}
            def apply(self, *objects):
                for item in objects:
                    if item["kind"] == "ConfigMap" and item["metadata"]["name"] == self.chart_config():
                        raise AssertionError("attempted update to installed immutable controller ConfigMap")
                applied.extend(objects)
            def kubectl(self, *args, **kwargs):
                raise AssertionError("scenario must not mutate or restart the controller")
        return Lab(), applied

    def test_immutable_write_guard_and_actual_prefix_only_install_fixture(self):
        lab, _ = self.fake_lab(base_config())
        with self.assertRaisesRegex(AssertionError, "installed immutable"):
            lab.apply(governance.configmap(lab.chart_config(), governance.STACKS,
                                          {"controller-config.yaml": "attempted changed data"}))
        lab, applied = self.fake_lab(governance.register_workflow(base_config()))
        scope = {**governance.__dict__, "lab": lab}
        exec(compile(self.prefix((HERE / "ondemand_governance.py").read_text()), "fixed-prefix", "exec"), scope)
        self.assertEqual([(item["kind"], item["metadata"]["name"]) for item in applied],
                         [("ConfigMap", "individual-review"), ("WorkflowTemplate", governance.ALIAS)])

    def test_missing_initial_registration_fails_before_fixture_mutation(self):
        lab, applied = self.fake_lab(base_config())
        scope = {**governance.__dict__, "lab": lab}
        with self.assertRaisesRegex(AssertionError, "Bootstrap did not register"):
            exec(compile(self.prefix((HERE / "ondemand_governance.py").read_text()), "fixed-prefix", "exec"), scope)
        self.assertEqual(applied, [])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Offline regressions for prerequisites and the scoped manual Kind setup."""
import argparse
import ast
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("kind_entry", HERE / "run.py")
entry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(entry)


class SetupPrerequisites(unittest.TestCase):
    def test_claim_roles_preserve_create_and_scope_stack_access(self):
        def rule(resource, verb, named=True):
            item = dict(apiGroups=["iacstack.io"], resources=[resource], verbs=[verb])
            if named:
                item["resourceNames"] = ["compose-manual", "compose-opa"]
            return item

        for mediated in (True, False):
            create = rule("iacstackclaims", "create", False)
            second = create if mediated else rule("iacstacks/status", "patch")
            role = dict(rules=[rule("iacstacks", "get"), second])
            entry.scope_claim_role(role, "compose-expire", mediated)
            self.assertEqual(role["rules"][0]["resourceNames"], ["compose-expire"])
            if mediated:
                self.assertEqual(second, rule("iacstackclaims", "create", False))
            else:
                self.assertEqual(second["resourceNames"], ["compose-expire"])
        for invalid in (rule("iacstackclaims", "create"), rule("iacstackclaims", "patch", False)):
            with self.assertRaises(AssertionError):
                entry.scope_claim_role(dict(rules=[rule("iacstacks", "get"), invalid]), "compose-opa", True)

    def test_individual_claim_uses_native_workflow_uid(self):
        workflow = entry.independent_template("iacstack-claim", True, "runner", "terraform")
        mutate = next(t for t in workflow["spec"]["templates"] if t["name"] == "mutate")
        uids = [v["value"] for v in mutate["container"]["env"] if v["name"] == "IACSTACK_WORKFLOW_UID"]
        self.assertEqual(uids, ["{{workflow.uid}}"])

    def make_lab(self, directory):
        args = argparse.Namespace(engine="tofu", scenario=["governed"],
                                  diagnostics=directory, timeout=1, keep_cluster=False)
        lab = entry.Lab(args)
        self.addCleanup(lab.cli_dir.cleanup)
        return lab

    def test_missing_go_or_curl_stops_before_docker_or_kind(self):
        class UnexpectedProvisioning(Exception):
            pass

        for missing_tool in ("go", "curl"):
            with self.subTest(tool=missing_tool), tempfile.TemporaryDirectory() as directory:
                lab = self.make_lab(directory)
                with patch.object(entry.shutil, "which",
                                  side_effect=lambda tool: None if tool == missing_tool else "/tools/" + tool), \
                        patch.object(entry, "command", side_effect=UnexpectedProvisioning) as command:
                    with self.assertRaisesRegex(AssertionError, "Depend.*" + missing_tool):
                        lab.setup()
                    command.assert_not_called()
                self.assertFalse(lab.diagnostics.exists())
                self.assertFalse(lab.created)
                self.assertFalse(lab.images_built)

    def test_complete_tools_reach_docker_info_first(self):
        class PreflightComplete(Exception):
            pass

        with tempfile.TemporaryDirectory() as directory:
            lab = self.make_lab(directory)
            with patch.object(entry.shutil, "which", return_value="/tools/available"), \
                    patch.object(entry, "command", side_effect=PreflightComplete) as command:
                with self.assertRaises(PreflightComplete):
                    lab.setup()
                command.assert_called_once_with("docker", "info")
            self.assertFalse(lab.diagnostics.exists())

    def test_manual_setup_installs_and_waits_every_product_crd(self):
        # Execute the actual two setup statements without provisioning anything.
        module = ast.parse((HERE / "run.py").read_text())
        lab_class = next(node for node in module.body
                         if isinstance(node, ast.ClassDef) and node.name == "Lab")
        setup = next(node for node in lab_class.body
                     if isinstance(node, ast.FunctionDef) and node.name == "setup")
        calls = [node for node in setup.body if isinstance(node, ast.Expr)
                 and isinstance(node.value, ast.Call)
                 and isinstance(node.value.func, ast.Attribute)
                 and node.value.func.attr == "kubectl"]
        apply = next(node for node in calls
                     if node.value.args and isinstance(node.value.args[0], ast.Constant)
                     and node.value.args[0].value == "apply"
                     and any(isinstance(value, ast.BinOp)
                             and isinstance(value.right, ast.Constant)
                             and value.right.value == "config/crd/iacstack.yaml"
                             for value in node.value.args))
        index = setup.body.index(apply)
        statements = ast.Module(body=setup.body[index:index + 2], type_ignores=[])
        observed = []

        class Recorder:
            def kubectl(self, *args):
                observed.append(args)

        exec(compile(statements, str(HERE / "run.py"), "exec"),
             {"self": Recorder(), "ROOT": entry.ROOT})
        crds = {}
        for path in (entry.ROOT / "config/crd").glob("*.yaml"):
            for document in yaml.safe_load_all(path.read_text()):
                if document and document.get("kind") == "CustomResourceDefinition":
                    crds[path] = document["metadata"]["name"]
        self.assertEqual(len(crds), 7)
        self.assertEqual(set(observed[0][2::2]), set(crds))
        self.assertEqual(observed[0][0], "apply")
        self.assertEqual(observed[1][0:2], ("wait", "--for=condition=Established"))
        self.assertEqual(set(observed[1][2:-1]),
                         {"crd/" + name for name in crds.values()})
        self.assertEqual(observed[1][-1], "--timeout=120s")


if __name__ == "__main__":
    unittest.main()

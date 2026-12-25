"""Offline Q03 fixture. --ansible also checks the tagged local tasks in CI."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

import jinja2
import yaml


HERE = Path(__file__).resolve().parent
REVISION = "a" * 40
ANSIBLE = "--ansible" in sys.argv


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "vars.json"
        self.intent = {
            "stack": "ansible-nginx", "namespace": "platform-system", "operation": "apply",
            "sourceRef": {"repository": "https://github.com/iacstack/iac-stack-controller.git",
                          "path": "labs/ansible-kind", "version": REVISION},
            "inputs": {"lab_heading": "007", "lab_show_title": False},
        }

    def invoke(self, raw=None):
        envelope = {"intent": self.intent, "lab_unrelated": "PRIVATE_MARKER"}
        return subprocess.run([sys.executable, "-B", HERE / "project_inputs.py", self.file],
                              env={**os.environ, "LAB_REVISION": REVISION},
                              input=raw or json.dumps(envelope), text=True, capture_output=True, check=False)

    def render(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        data = json.loads(self.file.read_text(encoding="utf-8"))
        play, = yaml.safe_load((HERE / "playbook.yaml").read_text(encoding="utf-8"))
        template = jinja2.Template(play["vars"]["desired_data"]["index.html"], undefined=jinja2.StrictUndefined)
        return data, template.render(data)

    def test_typed_page(self):
        data, html = self.render()
        self.assertEqual(set(data), {"lab_heading", "lab_show_title"})
        self.assertEqual(data["lab_heading"], "007")
        self.assertIs(data["lab_show_title"], False)
        self.assertEqual(html, "<!doctype html><h1>007</h1>")
        if ANSIBLE:
            subprocess.run(["ansible-playbook", "-i", "localhost,", HERE / "playbook.yaml",
                            "--tags", "projection", "--extra-vars", "@" + str(self.file)], check=True)

    def test_default_page(self):
        del self.intent["inputs"]
        data, html = self.render()
        self.assertIs(data["lab_show_title"], True)
        self.assertEqual(html, "<!doctype html><title>IaC Stack Ansible</title><h1>managed-by-ansible</h1>")

    def denied(self, raw=None):
        result = self.invoke(raw)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("PRIVATE_MARKER", result.stdout + result.stderr)
        self.assertFalse(self.file.exists())

    def test_deny_unexpected_inputs(self):
        for key in ("ansible_connection", "ansible_password", "ansible_python_interpreter",
                    "ansible_become", "api_headers", "lab_unrelated"):
            with self.subTest(key=key):
                self.intent["inputs"] = {key: "PRIVATE_MARKER"}
                self.denied()
        for key, bad in (("lab_show_title", "false"), ("lab_show_title", 0), ("lab_heading", 7),
                         ("lab_heading", "{{ lookup('pipe','PRIVATE_MARKER') }}"),
                         ("lab_heading", {"nested": "PRIVATE_MARKER"})):
            with self.subTest(key=key):
                self.intent["inputs"] = {key: bad}
                self.denied()
        self.intent["inputs"] = {"lab_heading": "007"}
        raw = json.dumps({"intent": self.intent})
        self.denied(raw.replace('"lab_heading": "007"', '"lab_heading": "PRIVATE_MARKER", "lab_heading": "007"'))

    def test_wrong_target(self):
        self.intent["sourceRef"]["version"] = "PRIVATE_MARKER"
        self.denied()

    def test_no_overwrite(self):
        self.file.write_text("PRIVATE_MARKER", encoding="utf-8")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(self.file.read_text(encoding="utf-8"), "PRIVATE_MARKER")


if __name__ == "__main__":
    if ANSIBLE:
        sys.argv.remove("--ansible")
    unittest.main()

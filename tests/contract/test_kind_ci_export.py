"""Kind CI publishes bounded metadata while native test outcomes remain authoritative."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/ci/export-kind-summary.py"
spec = importlib.util.spec_from_file_location("kind_summary", SCRIPT)
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/iacstack-kind-e2e.yml").read_text())
STEPS = WORKFLOW["jobs"]["kind-e2e"]["steps"]


class KindSummaryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.source = self.base / "source"
        self.source.mkdir()
        self.git("init", "-q")
        (self.source / "tracked").write_text("fixture\n")
        self.git("add", "tracked")
        self.git("-c", "user.email=fixture@example.invalid", "-c", "user.name=Fixture",
                 "commit", "-qm", "fixture")
        self.outputs = self.base / "step-output"
        self.outputs.touch()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.source), *args],
                                       stderr=subprocess.DEVNULL, text=True).strip()

    def run_export(self, **changes):
        values = dict(source=str(self.source), output=str(self.base / "export"), engine="tofu",
                      group="smoke", scenarios="quickstart", outcome="success", exit_code="0",
                      started_at="", finished_at="")
        values.update(changes)
        args = argparse.Namespace(**values)
        with patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.outputs)}):
            return summary.export(args)

    def test_only_typed_summary_exported_without_reading_diagnostics(self):
        diagnostics = self.base / "diagnostics"
        diagnostics.mkdir()
        sentinel = b"PRIVATE_SENTINEL_DO_NOT_EXPORT\x00\xff"
        names = ("candidate.tgz", "runner.bin", "run.log", "plan.json", "terraform.tfstate",
                 "controller-values.yaml", "kubeconfig", "configmaps.json")
        for name in names:
            (diagnostics / name).write_bytes(sentinel + b" PASS https://example.invalid/private")
        (diagnostics / "escape").symlink_to(self.base)
        self.assertEqual(self.run_export(started_at="2026-12-23T10:00:00Z",
                                         finished_at="2026-12-23T10:02:03Z"), 0)
        output = self.base / "export"
        self.assertEqual([p.name for p in output.iterdir()], ["summary.json"])
        raw = (output / "summary.json").read_bytes()
        self.assertNotIn(b"PRIVATE_SENTINEL", raw)
        self.assertNotIn(b"https://", raw)
        data = json.loads(raw)
        self.assertEqual(set(data), {"schema", "source", "selection", "execution"})
        self.assertEqual(data["source"], {"sha": self.git("rev-parse", "HEAD"),
                                          "tree": self.git("rev-parse", "HEAD^{tree}")})
        self.assertEqual(data["selection"], {"engine": "tofu", "group": "smoke", "scenarios": ["quickstart"]})
        self.assertEqual(data["execution"], {"step_outcome": "success", "exit_code": 0,
            "result": "passed", "started_at": "2026-12-23T10:00:00Z",
            "finished_at": "2026-12-23T10:02:03Z", "duration_seconds": 123})
        self.assertEqual(self.outputs.read_text(), "ready=true\n")
        for name in names:
            self.assertEqual((diagnostics / name).read_bytes(), sentinel + b" PASS https://example.invalid/private")

    def test_unknown_or_failed_execution_never_passes(self):
        for index, (outcome, code, result) in enumerate((
            ("failure", "17", "failed"), ("failure", "", "failed"),
            ("success", "17", "failed"), ("success", "", "incomplete"),
            ("", "0", "incomplete"), ("", "", "incomplete"),
            ("cancelled", "137", "cancelled"), ("skipped", "", "not_run"),
            ("skipped", "0", "incomplete"))):
            with self.subTest(outcome=outcome, code=code):
                path = self.base / str(index)
                self.assertEqual(self.run_export(output=str(path), outcome=outcome, exit_code=code), 1)
                item = json.loads((path / "summary.json").read_text())["execution"]
                self.assertEqual(item["result"], result)
                self.assertEqual(item["exit_code"], int(code) if code else None)
                self.assertNotEqual(item["result"], "passed")

    def test_invalid_metadata_refused_before_export_and_marker(self):
        for value in ({"engine": "secret"}, {"group": "private-url"},
                      {"scenarios": "quickstart SECRET"}, {"scenarios": "quickstart quickstart"},
                      {"outcome": "PASS"}, {"exit_code": "256"}, {"exit_code": "-1"},
                      {"exit_code": "0\nready=true"}, {"exit_code": "00"},
                      {"started_at": "SECRET", "finished_at": "SECRET"},
                      {"started_at": "2026-12-23T10:02:00Z", "finished_at": "2026-12-23T10:00:00Z"}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_export(**value)
            self.assertFalse((self.base / "export").exists())
            self.assertEqual(self.outputs.read_text(), "")

    def test_reject_existing_output_and_symlink_source_or_output(self):
        existing = self.base / "existing"
        existing.mkdir()
        (existing / "summary.json").write_text("SECRET")
        source_link = self.base / "source-link"
        source_link.symlink_to(self.source, target_is_directory=True)
        parent_link = self.base / "parent-link"
        parent_link.symlink_to(self.base, target_is_directory=True)
        output_link = self.base / "output-link"
        output_link.symlink_to(existing, target_is_directory=True)
        for changes in ({"output": str(existing)}, {"source": str(source_link)},
                        {"output": str(output_link)}, {"output": str(parent_link / "export")},
                        {"output": str(self.source / "export")}, {"source": str(self.source / ".git")}):
            with self.subTest(changes=changes), self.assertRaises((OSError, ValueError, subprocess.SubprocessError)):
                self.run_export(**changes)
            self.assertEqual(self.outputs.read_text(), "")
        self.assertEqual((existing / "summary.json").read_text(), "SECRET")

    def test_command_rejects_metadata_without_echoing_private_text(self):
        env = dict(os.environ, GITHUB_OUTPUT=str(self.outputs))
        run = subprocess.run([sys.executable, str(SCRIPT), "--source", str(self.source),
            "--output", str(self.base / "export"), "--engine", "PRIVATE_SENTINEL",
            "--group", "smoke", "--scenarios", "quickstart"], capture_output=True, text=True, env=env)
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("PRIVATE_SENTINEL", run.stdout + run.stderr)
        self.assertEqual(self.outputs.read_text(), "")

    def test_workflow_captures_original_exit_and_hides_raw_process_output(self):
        step = next(item for item in STEPS if item.get("id") == "kind")
        for code in (0, 17, 137):
            with self.subTest(code=code):
                runner = self.base / ("runner-" + str(code))
                fake_python = runner / "iacstack-venv/bin/python"
                fake_python.parent.mkdir(parents=True)
                fake_python.write_text("#!/bin/bash\nprintf 'PRIVATE_SENTINEL\\n'\nprintf 'PRIVATE_STDERR\\n' >&2\nexit " + str(code) + "\n")
                fake_python.chmod(0o700)
                outputs = runner / "outputs"
                outputs.touch()
                env = dict(os.environ, RUNNER_TEMP=str(runner), GITHUB_OUTPUT=str(outputs),
                           IAC_ENGINE="tofu", SCENARIOS="quickstart")
                run = subprocess.run(["bash", "-e", "-c", step["run"]], env=env,
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, code)
                self.assertIn("exit_code=" + str(code) + "\n", outputs.read_text())
                self.assertNotIn("PRIVATE", run.stdout + run.stderr)
                self.assertEqual((runner / "iacstack-diagnostics/run.log").read_text(),
                                 "PRIVATE_SENTINEL\nPRIVATE_STDERR\n")

    def test_upload_allowlist_and_native_gate_remain_fail_closed(self):
        exporter = next(item for item in STEPS if item.get("id") == "export")
        upload = next(item for item in STEPS if item.get("uses") == "actions/upload-artifact@v4")
        self.assertEqual(exporter["if"], "always()")
        self.assertEqual(exporter["env"]["KIND_OUTCOME"], "${{ steps.kind.outcome }}")
        self.assertEqual(exporter["env"]["KIND_EXIT_CODE"], "${{ steps.kind.outputs.exit_code }}")
        self.assertEqual(upload["if"], "${{ always() && steps.export.outputs.ready == 'true' }}")
        self.assertEqual(upload["with"]["path"], "${{ runner.temp }}/iacstack-export/summary.json")
        self.assertEqual(upload["with"]["if-no-files-found"], "error")
        self.assertFalse(any("continue-on-error" in item for item in STEPS))
        gate = WORKFLOW["jobs"]["gate"]
        self.assertIn('test "$MATRIX_RESULT" = success', gate["steps"][0]["run"])
        self.assertFalse(WORKFLOW["jobs"]["kind-e2e"]["strategy"]["fail-fast"])

    def test_allowlist_matches_every_existing_matrix_selection(self):
        import re
        expression = WORKFLOW["jobs"]["kind-e2e"]["strategy"]["matrix"]
        groups = {}
        entries = []
        for raw in re.findall(r"'(\{[^']+\})'", expression):
            entries.extend(json.loads(raw)["include"])
        for item in entries:
            self.assertIn(item["engine"], ("tofu", "terraform"))
            groups[item["group"]] = item["scenarios"]
        self.assertEqual(groups, summary.SELECTIONS)
        self.assertEqual(len(entries), 14)


if __name__ == "__main__":
    unittest.main()

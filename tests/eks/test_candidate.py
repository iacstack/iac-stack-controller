import json
from pathlib import Path
import tempfile
import unittest

from candidate import resolve, rendered, WORKFLOW


class CandidateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pins.json"
        self.pin = {"commit": "a"*40, "tree": "b"*40}
        self.data = {"active": "next", "candidates": {"next": self.pin, "old": dict(self.pin, commit="c"*40)}}
        self.path.write_text(json.dumps(self.data))

    def test_default_and_explicit(self):
        for name in ("", "next"):
            self.assertEqual(resolve(name, "up", self.path), self.pin)

    def test_no_other_source_or_injection(self):
        for name in ("main", "old", "../next", "next\nFOO=x", "a"*40):
            for op in ("preflight", "up", "test"):
                with self.assertRaises(ValueError):
                    resolve(name, op, self.path)

    def test_old_session_cleanup(self):
        for op in ("diagnose", "down"):
            self.assertEqual(resolve("old", op, self.path)["commit"], "c"*40)
            with self.assertRaises(ValueError):
                resolve("missing", op, self.path)

    def test_bad_pin(self):
        for key in ("commit", "tree"):
            self.pin[key] = "main"
            self.path.write_text(json.dumps(self.data))
            with self.assertRaises(ValueError):
                resolve(path=self.path)
            self.pin[key] = "d"*40

    def test_sync(self):
        source = WORKFLOW.read_text()
        updated = rendered(source, self.pin)
        self.assertEqual(updated, rendered(updated, self.pin))
        self.assertIn("EKS_CANDIDATE_SHA: '" + self.pin["commit"] + "'", updated)
        with self.assertRaises(ValueError):
            rendered(source + source, self.pin)

    def test_duplicate(self):
        self.path.write_text('{"active":"a","active":"b"}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            resolve(path=self.path)

    def test_same_source_for_cloud_and_offline(self):
        workflows = Path(__file__).resolve().parents[2] / ".github/workflows"
        for suffix in ("", "-fixtures"):
            text = (workflows / ("eks-homologation" + suffix + ".yml")).read_text()
            self.assertLess(text.index('candidate.py >> "$GITHUB_ENV"'), text.index("ref: ${{ env.EKS_CANDIDATE_SHA }}"))
            if not suffix:
                self.assertEqual(text, rendered(text, resolve()))
            else:
                self.assertNotIn("EKS_EXPECTED_CANDIDATE_TREE:", text)
        self.assertEqual(len(resolve()["tree"]), 40)

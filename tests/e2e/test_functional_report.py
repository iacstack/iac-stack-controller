"""Presentation-only examples. No cluster, suite, controller or subprocess."""

import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


MODULE = runpy.run_path(str(Path(__file__).with_name("functional_report.py")))
BASE = {"version": "0.8.0", "revision": "a" * 40}
CI = {
    "source": "ci", "run": 10, "job": 20,
    "start": "2026-01-01T00:00:00.1000000Z START case=deletion engine=tekton binary=tofu child=none check=scenario",
    "end": "2026-01-01T00:01:00.3000000Z FAIL case=deletion engine=tekton binary=tofu child=none check=scenario",
}
LOCAL = dict(source="local_kind", case="deletion", engine="tekton", binary="tofu",
             result="FAIL", first_divergence="observation", last_observed="waiting")
FIXTURE = dict(source="fixture", case="exclusive", observation="scheduled_inputs_preserved")


def report(*items):
    return MODULE["present"](dict(BASE, observations=list(items)))["observations"]


class Presentation(unittest.TestCase):
    def test_entrypoint_keeps_source_and_scope(self):
        payload = json.dumps(dict(BASE, observations=[CI]))
        with patch("sys.stdin", io.StringIO(payload)), patch("sys.stdout", io.StringIO()) as output:
            self.assertEqual(MODULE["main"](), 0)
        data = json.loads(output.getvalue())
        self.assertEqual(data["change_scope"], "report_only")
        self.assertEqual(data["revision"], BASE["revision"])
        self.assertEqual(data["version"], BASE["version"])
        row, = data["observations"]
        self.assertEqual((row["case"], row["result"], row["duration_seconds"]),
                         ("deletion", "FAIL", 60.2))
        self.assertTrue(row["expected"])
        for key in ("first_divergence", "location", "terminal", "timeout"):
            self.assertIsNone(row[key])

    def test_last_checkpoint_is_not_start_or_timeout_confirmation(self):
        end = "2026-01-01T00:01:01Z FAIL case=exclusive engine=argo binary=terraform child=Workflow check=line_12"
        row, = report(dict(source="ci", run=1, job=2, end=end, checkpoint_at="2026-01-01T00:00:00Z",
                           timeout="suspected", timeout_limit_seconds=60))
        self.assertEqual(row["location"], "line_12")
        self.assertIsNone(row["first_divergence"])
        self.assertIsNone(row["duration_seconds"])
        self.assertEqual(row["checkpoint_gap_seconds"], 61)
        self.assertEqual(row["timeout"], "suspected")
        self.assertIsNone(row["terminal"])

    def test_local_context_does_not_fill_remote_gaps(self):
        ci, local = report(CI, dict(LOCAL, line=14, target="preserved"))
        self.assertIsNone(ci["first_divergence"])
        self.assertIsNone(ci["target"])
        self.assertEqual(local["first_divergence"], "observation")
        self.assertEqual(local["location"], "line_14")
        self.assertEqual(local["last_observed"], "waiting")
        self.assertIsNone(local["terminal"])

    def test_fixture_is_partial(self):
        row, = report(FIXTURE)
        self.assertEqual(row["result"], "partial")
        self.assertIsNone(row["engine"])
        self.assertIsNone(row["terminal"])
        self.assertEqual(row["observed"], "scheduled_inputs_preserved")

    def test_explicit_observations_are_distinct(self):
        first, second = report(dict(LOCAL, timeout="confirmed"),
                               dict(LOCAL, result="PASS", first_divergence=None,
                                    terminal="Destroyed", target="removed"))
        self.assertEqual(first["timeout"], "confirmed")
        self.assertIsNone(first["terminal"])
        self.assertEqual((second["result"], second["terminal"]), ("PASS", "Destroyed"))

    def test_separate_scenarios_and_chronology(self):
        for start in (CI["start"].replace("tofu", "terraform"),
                      CI["start"].replace("00:00:00", "00:02:00")):
            with self.assertRaises(ValueError):
                report(dict(CI, start=start))

    def test_missing_end_is_incomplete(self):
        start_only = dict(CI, attempt=2)
        del start_only["end"]
        row, = report(start_only)
        self.assertEqual((row["attempt"], row["result"]), (2, "incomplete"))
        for key in ("duration_seconds", "timeout", "terminal"):
            self.assertIsNone(row[key])

    def test_incomplete_preparation_and_unknown_fields(self):
        row, = report(dict(LOCAL, result="incomplete", first_divergence="preparation",
                           last_observed="preparation"))
        self.assertEqual(row["result"], "incomplete")
        self.assertIsNone(row["duration_seconds"])
        with self.assertRaises(ValueError):
            report(dict(LOCAL, extra="unstructured note"))


if __name__ == "__main__":
    unittest.main()

"""Synthetic marker streams only. No test runner or product imports."""

import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


MODULE = runpy.run_path(str(Path(__file__).with_name("functional_capture.py")))


def stream(*events, source="fixture"):
    header = dict(version="0.8.0", source=source, origin="synthetic", expected={"sample": "PASS"})
    return [json.dumps(header), *events]


def marker(event, second, engine="none", check="scenario", extra=""):
    stamp = "" if second is None else f"2026-01-01T00:00:{second:02d}Z "
    return f"{stamp}{event} case=sample engine={engine} binary=none child=none check={check}{extra}"


def rows(*events):
    return MODULE["capture"](stream(*events))["observations"]


class Capture(unittest.TestCase):
    def test_interleaved_and_repeated(self):
        a, b, c = rows(marker("START", 1, "argo"), marker("START", 2, "tekton"),
                       marker("PASS", 4, "tekton"), marker("FAIL", 5, "argo"),
                       marker("START", 6, "argo"), marker("PASS", 9, "argo"))
        self.assertEqual([v["duration_seconds"] for v in (a, b, c)], [2, 4, 3])
        self.assertEqual((b["expected"], b["observed"]), ("PASS", "FAIL"))
        self.assertIsNone(b["terminal"])

    def test_only_explicit_observations(self):
        row, = rows(marker("START", 1), marker("ASSERT", 3),
                    marker("FAIL", 7, check="line_42", extra=" divergence=wait timeout=suspected"))
        self.assertEqual((row["location"], row["first_divergence"]), ("line_42", "wait"))
        self.assertEqual(row["timeout"], "suspected")
        self.assertIsNone(row["terminal"])

    def test_timeout_and_incomplete(self):
        a, b = rows(marker("START", 1), marker("TIMEOUT", 5), marker("START", 6))
        self.assertEqual((a["timeout"], a["duration_seconds"]), ("confirmed", 4))
        self.assertEqual(b["observed"], "incomplete")
        self.assertIsNone(b["timeout"])
        self.assertIsNone(b["duration_seconds"])

    def test_blank_separator_and_final_newline(self):
        row, = rows(marker("START", 1), "\r\n", marker("PASS", 3), "\n")
        self.assertEqual(row["duration_seconds"], 2)

    def test_missing_boundaries(self):
        a, b = rows(marker("PASS", 9), marker("START", None), marker("FAIL", None))
        for row in (a, b):
            self.assertIsNone(row["duration_seconds"])
            self.assertIsNone(row["timeout"])

    def test_ambiguous_pairing(self):
        for event in (marker("START", 5), marker("FAIL", 2)):
            with self.assertRaises(ValueError):
                rows(marker("START", 4), event)

    def test_entrypoint_distinguishes_simulated_sources(self):
        for source in ("fixture", "execution"):
            events = stream(marker("PASS", 2, extra=" terminal=Completed"), source=source)
            with patch("sys.stdin", io.StringIO("\n".join(events))), patch("sys.stdout", io.StringIO()) as out:
                self.assertEqual(MODULE["main"](), 0)
            data = json.loads(out.getvalue())
            self.assertEqual((data["origin"], data["source"]), ("synthetic", source))
            self.assertEqual(data["observations"][0]["terminal"], "Completed")

    def test_only_bounded_output(self):
        row, = rows(marker("FAIL", 1, check="example_detail"))
        self.assertNotIn("example_detail", json.dumps(row))
        events = stream(marker("PASS", 1), "unstructured example")
        with patch("sys.stdin", io.StringIO("\n".join(events))), \
                patch("sys.stdout", io.StringIO()) as out, patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(MODULE["main"](), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().strip(), "Invalid evidence stream")


if __name__ == "__main__":
    unittest.main()

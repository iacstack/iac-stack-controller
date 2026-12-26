"""Only the synthetic reporting pipeline. No discovery or product imports."""

from pathlib import Path
import subprocess
import sys
import unittest


INPUT = """\
{"version":"0.8.0","source":"fixture","origin":"synthetic","expected":{"sample":"PASS","count":"PASS","format":"PASS"}}
2026-01-01T00:00:00Z START case=sample engine=none binary=none child=none check=scenario
2026-01-01T00:00:01Z PASS case=sample engine=none binary=none child=none check=completed terminal=Completed
2026-01-01T00:00:02Z START case=count engine=none binary=none child=none check=scenario
2026-01-01T00:00:02.125Z FAIL case=count engine=none binary=none child=none check=line_12 divergence=observation timeout=suspected
2026-01-01T00:00:03Z BLOCKED case=format engine=none binary=none child=none check=scenario terminal=Blocked
"""

EXPECTED = """\
change_scope=report_only origin=synthetic source=fixture version=0.8.0
case\tengine\tbinary\texpected\tobserved\tduration_seconds\tterminal\ttimeout\tfirst_divergence\tlocation
sample\tnone\tnone\tPASS\tPASS\t1.0\tCompleted\t-\t-\t-
count\tnone\tnone\tPASS\tFAIL\t0.125\t-\tsuspected\tobservation\tline_12
format\tnone\tnone\tPASS\tBLOCKED\t-\tBlocked\t-\t-\t-
"""


class ReportPipeline(unittest.TestCase):
    def test_marker_report(self):
        script = Path(__file__).with_name("functional_report.py")
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(script), "--markers"],
            input=INPUT, text=True, stdout=subprocess.PIPE, check=True, timeout=10,
        )
        self.maxDiff = None
        self.assertEqual(result.stdout, EXPECTED)
        print(result.stdout, end="")


if __name__ == "__main__":
    unittest.main(verbosity=2)

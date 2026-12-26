"""Check the source before any release-time version overrides."""
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


class ChartMetadata(unittest.TestCase):
    def test_controller_chart_target(self):
        chart = ROOT / "charts/iacstack-controller"
        meta = yaml.safe_load((chart / "Chart.yaml").read_text())
        self.assertEqual(meta["version"], "0.8.0")
        self.assertEqual(meta["appVersion"], "v" + meta["version"])
        image = yaml.safe_load((chart / "values.yaml").read_text())["image"]
        self.assertEqual((image["tag"], image["digest"]), ("", ""))
        heading = "## " + meta["appVersion"] + " "
        changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertTrue(next(line for line in changes.splitlines()
                             if line.startswith("## v")).startswith(heading))

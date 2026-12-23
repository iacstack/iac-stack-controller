#!/usr/bin/env python3
"""Prevent a public candidate upload from bypassing the distribution review."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


def guarded_candidate_upload(workflow):
    block = re.search(r"(?ms)^  package:\n(.*?)(?=^  [a-zA-Z_]+:|\Z)", workflow)
    if not block:
        return False
    steps = block.group(1)
    uploads = list(re.finditer(r"uses: actions/upload-artifact@", steps))
    guards = list(re.finditer(r"run: python3 scripts/check-license\.py --release\s*\n", steps))
    return bool(uploads) and all(any(g.start() < u.start() for g in guards) for u in uploads)


class PublicDistribution(unittest.TestCase):
    def test_real_candidate_upload_has_a_prior_release_guard(self):
        workflow = (ROOT/".github/workflows/release-candidate.yml").read_text()
        self.assertTrue(guarded_candidate_upload(workflow))

    def test_missing_normal_or_late_check_cannot_authorize_upload(self):
        template = "jobs:\n  package:\n    steps:\n      %s\n  promote:\n    steps: []\n"
        upload = "- uses: actions/upload-artifact@v4"
        release = "- run: python3 scripts/check-license.py --release\n      "
        normal = "- run: python3 scripts/check-license.py\n      "
        self.assertTrue(guarded_candidate_upload(template % (release+upload)))
        for steps in [upload, normal+upload, upload+"\n      "+release]:
            with self.subTest(steps=steps):
                self.assertFalse(guarded_candidate_upload(template % steps))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Apache boundaries and deterministic gate tests in isolated synthetic repos."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ProjectLicense(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.review = json.loads((ROOT / 'licensing/release-review.json').read_text())
        names = set(self.review['preservedFiles']) | {
            'LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md', 'go.mod', 'go.sum',
            'docs/licensing.md', 'website/package-lock.json',
            'licensing/release-review.json', 'licensing/go-modules.json',
            'licensing/frontend-components.json', 'scripts/check-license.py',
            'scripts/check-source-inputs.py', 'scripts/collect-licenses.sh',
            'scripts/package-corresponding-source.sh',
            'charts/iacstack-controller/LICENSE',
        }
        for name in names:
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.git('init', '-q')
        self.commit()

    def git(self, *args):
        return subprocess.run(['git', '-c', 'user.name=license fixture',
            '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
            *args], cwd=self.repo, check=True, text=True, capture_output=True)

    def commit(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'isolated synthetic fixture')

    def check(self, *args):
        return subprocess.run([sys.executable, 'scripts/check-license.py', *args],
            cwd=self.repo, text=True, capture_output=True)

    def save_review(self):
        (self.repo / 'licensing/release-review.json').write_text(json.dumps(self.review) + '\n')
        self.commit()

    def test_current_choice_and_historical_grant_are_distinct(self):
        current = (self.repo / 'LICENSE').read_bytes()
        previous = (self.repo / 'LICENSES/AGPL-3.0-only.txt').read_bytes()
        self.assertEqual(hashlib.sha256(current).hexdigest(),
            'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30')
        self.assertNotEqual(current, previous)
        self.assertEqual(self.review['projectLicense'], 'Apache-2.0')
        self.assertEqual(self.check().returncode, 0)

    def test_unresolved_record_still_blocks_release(self):
        self.review.update(status='blocked', unresolved=['Synthetic unresolved distribution condition'])
        self.save_review()
        result = self.check('--release')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('RELEASE BLOCKED', result.stdout + result.stderr)

    def test_synthetic_approval_without_input_binding_is_rejected(self):
        self.review.update(status='approved', unresolved=[])
        self.review.pop('reviewedInputsSHA256', None)
        self.save_review()
        result = self.check('--release')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('does not bind', result.stdout + result.stderr)

    def test_synthetic_bound_approval_is_invalidated_by_later_inputs(self):
        self.review.update(status='approved', unresolved=[])
        self.save_review()
        result = self.check('--review-input-digest')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.review['reviewedInputsSHA256'] = result.stdout.strip().splitlines()[-1]
        self.save_review()
        # Apache adds no requirement to attest publication of the project's own source.
        self.assertEqual(self.check('--release').returncode, 0)
        target = self.repo / 'THIRD_PARTY_NOTICES.md'
        target.write_text(target.read_text() + '\nNew reviewed input.\n')
        self.commit()
        result = self.check('--release')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('does not bind', result.stdout + result.stderr)

    def test_prior_license_notice_tamper_is_rejected(self):
        target = self.repo / 'LICENSES/controller-agpl-NOTICE.txt'
        target.write_text('replaced historical notice\n')
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Preserved third-party/history file changed', result.stdout + result.stderr)

    def test_modified_official_text_is_rejected(self):
        target = self.repo / 'LICENSE'
        target.write_bytes(target.read_bytes() + b'Additional condition\n')
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Official Apache text changed', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()

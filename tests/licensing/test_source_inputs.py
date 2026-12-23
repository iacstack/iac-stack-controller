#!/usr/bin/env python3
"""Exercise the source/binary input boundary in an isolated Git fixture."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[2] / 'scripts/check-source-inputs.py'

class SourceInputs(unittest.TestCase):
    def test_snapshot_boundary(self):
        with tempfile.TemporaryDirectory(prefix='source-inputs-') as directory:
            root = Path(directory)
            (root/'scripts').mkdir()
            (root/'cmd').mkdir()
            shutil.copyfile(GUARD, root/'scripts/check-source-inputs.py')
            (root/'cmd/main.go').write_text('package main\n')
            (root/'.gitignore').write_text('/dist/\n*.log\n')
            def git(*args):
                subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
            git('init', '-q')
            git('add', '.')
            git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')
            def accepted():
                return subprocess.run(['python3', 'scripts/check-source-inputs.py'], cwd=root, capture_output=True).returncode == 0
            self.assertTrue(accepted())
            (root/'dist').mkdir()
            (root/'dist/build.log').write_text('generated output')
            self.assertTrue(accepted())
            added = root/'cmd/extra.go'
            added.write_text('package main\n')
            self.assertFalse(accepted(), 'untracked Go source accepted')
            added.unlink()
            ignored = root/'cmd/embedded.log'
            ignored.write_text('could be a build input')
            self.assertFalse(accepted(), 'ignored source-tree input accepted')
            ignored.unlink()
            (root/'cmd/main.go').write_text('package changed\n')
            self.assertFalse(accepted(), 'modified tracked input accepted')

if __name__ == '__main__':
    unittest.main()

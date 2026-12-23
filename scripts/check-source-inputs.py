#!/usr/bin/env python3
"""Reject workspace inputs absent from the committed source snapshot."""
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
def git(*args):
    return subprocess.check_output(['git', *args], cwd=root)
if subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'], cwd=root).returncode:
    raise SystemExit('SOURCE BLOCKED: commit tracked changes before packaging or review')
# Normal untracked files are never part of git archive. Also inspect ignored
# files inside actual code, legal, chart and website source inputs. Build/cache
# output outside these roots (for example dist/ and node_modules/) is allowed.
roots = ['api', 'cmd', 'internal', 'LICENSES', 'scripts', 'charts', 'policies',
         'profiles', 'catalog', 'website/content', 'website/layouts',
         'website/assets', 'website/static']
if git('ls-files', '--others', '--exclude-standard', '-z') or git('ls-files', '--others', '-z', '--', *roots):
    raise SystemExit('SOURCE BLOCKED: untracked build/source inputs are absent from the committed snapshot')

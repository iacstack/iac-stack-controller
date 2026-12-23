#!/usr/bin/env python3
"""Verify legal files and keep unresolved release reviews fail-closed."""
# SPDX-License-Identifier: AGPL-3.0-only
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LICENSE_SHA256='0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0'
p=argparse.ArgumentParser();p.add_argument('--release',action='store_true');p.add_argument('--review-input-digest',action='store_true');a=p.parse_args()
def review_digest():
 subprocess.run(['python3',str(ROOT/'scripts/check-source-inputs.py')],cwd=ROOT,check=True)
 names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).split(b'\0')
 files={n.decode():hashlib.sha256((ROOT/n.decode()).read_bytes()).hexdigest() for n in names if n and n!=b'licensing/release-review.json'}
 return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()
if a.review_input_digest:
 print(review_digest());raise SystemExit(0)
assert hashlib.sha256((ROOT/'LICENSE').read_bytes()).hexdigest()==LICENSE_SHA256,'Official AGPL text changed'
assert 'AGPL-3.0-only' in (ROOT/'NOTICE').read_text()
for file in ['THIRD_PARTY_NOTICES.md','LICENSES/Apache-2.0.txt','docs/licensing.md','scripts/collect-licenses.sh','scripts/package-corresponding-source.sh']:
 assert (ROOT/file).is_file(),file
review=json.loads((ROOT/'licensing/release-review.json').read_text())
inventory=json.loads((ROOT/'licensing/go-modules.json').read_text())
for file,key in [('go.mod','goModSHA256'),('go.sum','goSumSHA256')]:
 assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest()==inventory[key],'Linked-module inventory is stale: '+file
frontend=json.loads((ROOT/'licensing/frontend-components.json').read_text())
assert hashlib.sha256((ROOT/'website/package-lock.json').read_bytes()).hexdigest()==frontend['packageLockSHA256'],'Frontend inventory is stale'
assert review['projectLicense']=='AGPL-3.0-only'
assert review['status'] in ['blocked','approved']
for file,expected in review['preservedFiles'].items():
 assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest()==expected,'Preserved third-party/history file changed: '+file
chart=ROOT/'charts/iacstack-controller'
if chart.exists():assert (chart/'LICENSE').read_bytes()==(ROOT/'LICENSE').read_bytes()
if a.release:
 subprocess.run(['python3',str(ROOT/'scripts/check-source-inputs.py')],cwd=ROOT,check=True)
if a.release and (review['status']!='approved' or review['unresolved']):
 raise SystemExit('RELEASE BLOCKED: complete the artifact-specific rights, notices, source-availability and redistribution review in licensing/release-review.json')
if a.release and review.get('reviewedInputsSHA256')!=review_digest():
 raise SystemExit('RELEASE BLOCKED: approval does not bind the current tracked source/legal/build inputs; refresh the review input digest')
print('PASS: AGPL-3.0-only text/scope and preserved licenses; release review '+review['status'])

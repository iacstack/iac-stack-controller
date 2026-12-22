#!/usr/bin/env python3
"""Package only the public source; no run/cache/credential directory may enter downloads."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
root=Path(__file__).resolve().parents[1]/'static/examples/policy-gate'
p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');a=p.parse_args()
names=['Dockerfile','README.md','build-runner.sh','kind-example.sh','wait-for-review.sh','workflow-terraform.yaml','workflow-opentofu.yaml','stack-terraform.yaml','stack-opentofu.yaml','controller-values.yaml','namespaces.yaml','rbac.yaml']
for directory in ['scripts','policies','module']:
 names += [f.relative_to(root).as_posix() for f in sorted((root/directory).iterdir()) if f.is_file() and f.suffix in ['.sh','.yaml','.rego','.tf']]
manifest={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in sorted(names)}
target=root/'source.zip'
if a.check:
 stored=json.loads((root/'manifest.json').read_text())
 if stored!=manifest:raise SystemExit('Public source manifest is stale')
 with zipfile.ZipFile(target) as archive:
  if set(archive.namelist())!=set(names):raise SystemExit('Unexpected/missing download files')
  for name in names:
   if archive.read(name)!=(root/name).read_bytes():raise SystemExit('Download differs from tested source: '+name)
 print('PASS: downloadable source equals the public YAML/scripts/module')
else:
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
  for name in sorted(names):
   info=zipfile.ZipInfo(name,(2026,12,22,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
   info.external_attr=(0o755 if Path(name).suffix in ['.sh','.py'] else 0o644)<<16
   archive.writestr(info,(root/name).read_bytes())
 (root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 print('Packaged public source:',len(names),'files')

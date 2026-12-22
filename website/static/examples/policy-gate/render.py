#!/usr/bin/env python3
"""Substitute example configuration only; the workflow is the checked-in YAML."""
import argparse
from pathlib import Path
import re
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('file',choices=['workflow.yaml','stack.yaml','controller-values.yaml'])
p.add_argument('--engine',choices=['terraform','opentofu'],required=True)
p.add_argument('--image',required=True)
p.add_argument('--revision',required=True)
a=p.parse_args()
if not re.fullmatch('[a-f0-9]{40}',a.revision):p.error('revision must be an immutable example commit SHA')
if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/@-]{0,254}',a.image):p.error('invalid image reference')
text=Path(__file__).with_name(a.file).read_text()
print(text.replace('__ENGINE__',a.engine).replace('__RUNNER_IMAGE__',a.image).replace('__SOURCE_REVISION__',a.revision),end='')

#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Offline project, exact Git revision and nested path, disposable runtime dependencies.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work" PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1
mkdir -p "$work/repo/module" "$work/collection/plugins/filter"
cd "$work/collection"
cat >galaxy.yml <<'YAML'
namespace: fixture
name: localdemo
version: 1.0.0
readme: README.md
authors: [Fixture]
license: [Apache-2.0]
YAML
echo fixture >README.md
cat >plugins/filter/custom.py <<'PY'
from runner_fixture import value

class FilterModule:
    def filters(self):
        return {"decorate": lambda arg: value + arg}
PY
ansible-galaxy collection build --output-path "$work/repo/module"
cd "$work/repo/module"
cat >requirements.yml <<'YAML'
collections:
  - name: ./fixture-localdemo-1.0.0.tar.gz
    type: file
YAML
python - <<'PY'
from pathlib import Path
from zipfile import ZipFile
import hashlib
import importlib.util
assert importlib.util.find_spec("runner_fixture") is None
wheel = Path("runner_fixture-1.0-py3-none-any.whl")
info = "runner_fixture-1.0.dist-info/"
with ZipFile(wheel, "w") as z:
    z.writestr("runner_fixture.py", "value = 'runtime-'")
    z.writestr(info+"METADATA", "Metadata-Version: 2.1\nName: runner-fixture\nVersion: 1.0\n")
    z.writestr(info+"WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
    z.writestr(info+"RECORD", "".join(name+",,\n" for name in [*z.namelist(),info+"RECORD"]))
Path("requirements.txt").write_text("./"+wheel.name+" --hash=sha256:"+hashlib.sha256(wheel.read_bytes()).hexdigest()+"\n")
PY
echo 'localhost ansible_connection=local ansible_python_interpreter=auto_silent' >hosts
cat >playbook.yml <<'YAML'
- hosts: localhost
  gather_facts: false
  tasks:
    - ansible.builtin.copy:
        dest: "{{ lookup('env', 'HOME') }}/fixture-result"
        content: "{{ 'verified' | fixture.localdemo.decorate }}"
        mode: '0600'
YAML
cd "$work/repo"
git init -q
git add .
git -c user.name=fixture -c user.email=fixture@example.invalid commit -qm fixture
revision=$(git rev-parse HEAD)
git clone -q --no-local "$work/repo" "$work/checkout"
cd "$work/checkout/module"
git checkout -q --detach "$revision"
test "$(git rev-parse HEAD)" = "$revision"
mkdir -p "$work/attempt" "$work/collections" "$work/python"
export PYTHONPATH="$work/python" ANSIBLE_COLLECTIONS_PATH="$work/collections"
python -m pip install --no-index --require-hashes --target "$PYTHONPATH" -r requirements.txt
ansible-galaxy collection install --offline -r requirements.yml -p "$ANSIBLE_COLLECTIONS_PATH"
python - <<'PY'
from pathlib import Path
import ansible_runner
import os

project = Path.cwd()
home = Path.home()
marker = home / "fixture-result"
for phase, count in (("check", 1), ("apply", 1), ("repeat", 0)):
    result = ansible_runner.run(private_data_dir=str(home / "attempt"), project_dir=str(project),
        inventory=str(project / "hosts"), playbook="playbook.yml", ident=phase,
        cmdline="--check" if phase == "check" else "", quiet=True, suppress_env_files=True,
        envvars={k: os.environ[k] for k in ("PYTHONPATH", "ANSIBLE_COLLECTIONS_PATH", "HOME")}, timeout=90)
    assert result.rc == 0 and result.status == "successful" and result.stats["ok"]["localhost"]
    assert result.stats["changed"].get("localhost", 0) == count
    if phase == "check":
        assert not marker.exists()
    else:
        assert marker.read_text() == "runtime-verified"
    print("PASS", phase, count)
marker.unlink()
PY

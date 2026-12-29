#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Offline smoke test. Build the local image from examples/ansible-nginx/Dockerfile first.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
docker run -i --rm --network none --pull=never --tmpfs /site:rw,uid=10001,gid=10001 \
    -v "$root/scripts/ansible:/tools:ro" -v "$root/examples/ansible-nginx:/project:ro" \
    -e WORK_DIR=/tmp/work --entrypoint bash "${1:-iacstack-ansible-runner:0.8.5}" -seu <<'CHECK'
umask 077
mkdir -p "$WORK_DIR"
echo '{"inputs":{"message":"Runner smoke check"}}' > /tmp/vars.json
export ANSIBLE_CONFIG=/tmp/ansible.cfg
echo '[defaults]' > "$ANSIBLE_CONFIG"
for phase in prepare syntax check recheck apply verify; do
    python3 /tools/runner.py "$phase" /project >> /tmp/events
    if [[ "$phase" == check ]]; then
        jq -e '.changed' /tmp/review.json >/dev/null
        test ! -e /site/index.html
    fi
done
grep -q 'Runner smoke check' /site/index.html
jq -e '.changed == false' /tmp/review.json >/dev/null
jq -se 'all(.source == "ansible-runner") and
        any(.event == "runner_on_ok" and .changed) and
        ([.[] | select(.event == "finished" and .rc == 0 and .duration_ms >= 0) | .phase]
         == ["syntax","check","recheck","apply","verify"])' /tmp/events >/dev/null
if grep -q 'Runner smoke check' /tmp/events; then exit 1; fi

# A failed check must not reuse the previous review or expose the input.
echo '{"inputs":{"message":"invalid_test_value"}}' > /tmp/vars.json
if python3 /tools/runner.py check /project > /tmp/failed; then exit 1; fi
test ! -e /tmp/review.json
if grep -q 'invalid_test_value' /tmp/failed; then exit 1; fi
jq -se 'any(.event == "runner_on_failed") and any(.event == "finished" and .rc != 0)' /tmp/failed >/dev/null
echo changed > "$WORK_DIR/ansible-deps/python/changed"
if python3 /tools/runner.py apply /project > /tmp/blocked; then exit 1; fi
jq -e '.kind == "DependenciesChanged"' /tmp/blocked >/dev/null

# Exercise both Galaxy groups and pip from local fixtures with networking disabled.
export WORK_DIR=/tmp/with-dependencies
mkdir -p "$WORK_DIR"
cd /tmp
mkdir -p sample/role/{tasks,meta} sample/plugin/roles/show/tasks
cd sample
printf '%s\n' '---' 'dependencies: []' >role/meta/main.yml
printf '%s\n' '- ansible.builtin.set_fact: {from_role: true}' >role/tasks/main.yml
tar -czf role.tar.gz role
echo '- ansible.builtin.set_fact: {from_collection: true}' >plugin/roles/show/tasks/main.yml
cd plugin
cat > galaxy.yml <<'GALAXY'
namespace: example
name: smoke
version: 1.0.0
readme: README.md
authors: [test]
GALAXY
echo example >README.md
ansible-galaxy collection build --output-path /tmp/sample >/dev/null
cd ..
python3 - <<'PY'
import zipfile
with zipfile.ZipFile("fixture-1.0-py3-none-any.whl","w") as z:
    z.writestr("fixture.py","value=True\n")
    z.writestr("fixture-1.0.dist-info/METADATA","Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n")
    z.writestr("fixture-1.0.dist-info/WHEEL","Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
    z.writestr("fixture-1.0.dist-info/RECORD","fixture.py,,\n")
PY
echo ./fixture-1.0-py3-none-any.whl > requirements.txt
cat > requirements.yml <<'REQ'
roles:
  - name: localrole
    src: /tmp/sample/role.tar.gz
collections:
  - name: /tmp/sample/example-smoke-1.0.0.tar.gz
    type: file
REQ
mkdir filter_plugins
cat > filter_plugins/probe.py <<'PY'
import fixture
class FilterModule:
    def filters(self):
        return {"loaded": lambda x: x and fixture.value}
PY
cat >playbook.yml <<'PLAY'
- hosts: localhost
  gather_facts: false
  roles: [localrole, example.smoke.show]
  tasks:
  - ansible.builtin.assert:
      that: ["from_role", "from_collection | loaded"]
  - ansible.builtin.debug:
      msg: "private logs test"
PLAY
for phase in prepare check apply; do
    python3 /tools/runner.py "$phase" "$PWD" >> /tmp/optional
done
jq -se 'any(.event == "ready" and .groups == 3) and any(.phase == "apply" and .rc == 0)' /tmp/optional >/dev/null
if grep -q "private logs test" /tmp/optional; then exit 1; fi
echo "PASS: Runner events, local page, failed check, dependency integrity and installation"
CHECK

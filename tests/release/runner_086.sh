#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Runs inside a non-root, network-isolated runner with writable /tmp.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
export HOME="$work" CHECKPOINT="$work/marker"
case "$1" in
  runner-ansible)
    python -m pip check
    python - <<'PY'
import importlib.metadata as m
import sys
assert sys.version_info[:3] == (3, 12, 16)
assert m.version('ansible-core') == '2.21.7'
assert m.version('ansible-runner') == '2.4.3'
PY
    mkdir project inventory
    echo 'localhost ansible_connection=local ansible_python_interpreter=auto_silent' > inventory/hosts
    cat > project/test.yml <<'PLAY'
- hosts: localhost
  gather_facts: false
  tasks:
    - ansible.builtin.copy:
        dest: "{{ lookup('env', 'CHECKPOINT') }}"
        content: "installed"
        mode: '0600'
      when: not (cleanup | default(false))
    - ansible.builtin.file:
        path: "{{ lookup('env', 'CHECKPOINT') }}"
        state: absent
      when: cleanup | default(false)
PLAY
    for pass in first repeat remove; do
      if [[ "$pass" == remove ]]; then
        mkdir -p env
        echo 'cleanup: true' >env/extravars
      fi
      ansible-runner run "$work" -p test.yml -i "$pass"
      python - "$pass" <<'PY'
import glob, json, sys
name = sys.argv[1]
events = [json.load(open(f)) for f in glob.glob('artifacts/'+name+'/job_events/*.json')]
stats, = [e['event_data'] for e in events if e['event']=='playbook_on_stats']
assert not stats['failures'] and not stats['dark']
assert stats['changed'].get('localhost',0) == int(name != 'repeat')
PY
      if [[ "$pass" != remove ]]; then test "$(cat marker)" = installed; fi
    done
    test ! -e marker
    ;;
  runner-terraform|runner-opentofu)
    if [[ "$1" == runner-terraform ]]; then
      tool=terraform
      terraform version | grep -Fx 'Terraform v1.17.3'
    else
      tool=tofu
      tofu version | grep -Fx 'OpenTofu v1.13.13'
    fi
    cat >main.tf <<'TF'
resource "terraform_data" "test" {
  input = "installed"
}
output "status" {
  value = terraform_data.test.output
}
TF
    export CHECKPOINT_DISABLE=1
    "$tool" init -input=false
    "$tool" plan -out=plan
    "$tool" apply -input=false plan
    test "$("$tool" output -raw status)" = installed
    "$tool" plan -detailed-exitcode
    "$tool" destroy -auto-approve
    test -z "$("$tool" state list)"
    ;;
  *) exit 2 ;;
esac

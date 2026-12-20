#!/usr/bin/env bash
set -euo pipefail

test "$(id -u):$(id -g)" = 10001:10001
terraform version | grep -Fx 'Terraform v1.17.2'
iacstack --help
ansible --version | grep -F 'core 2.20.12'
plugin_version="$(session-manager-plugin --version)"
echo "Session Manager plugin $plugin_version"
test "$plugin_version" = '1.2.896.0'
ansible-doc -t connection amazon.aws.aws_ssm >/dev/null
ansible-galaxy collection list amazon.aws | tee /dev/stderr | awk '$1=="amazon.aws" && $2=="12.1.0" {found=1} END {exit !found}'
python -c 'import boto3, botocore; assert boto3.__version__ == botocore.__version__ == "1.43.0"'
pip check
if command -v tofu; then echo "Unexpected OpenTofu binary" >&2; exit 1; fi

lab="$(mktemp -d)"
trap 'rm -rf "$lab"' EXIT
cd "$lab"
cat >play.yml <<'EOF'
---
- hosts: localhost
  gather_facts: false
  connection: local
  tasks:
    - name: Maintain a small local file
      ansible.builtin.copy:
        content: 'iacstack-ansible-smoke'
        dest: "{{ marker_path }}"
        mode: '0600'
EOF
export ANSIBLE_NOCOLOR=1
ansible-playbook -i localhost, -e "marker_path=$lab/marker" play.yml | tee pass-1.log
grep -E 'changed=1 .*failed=0' pass-1.log
test "$(cat marker)" = 'iacstack-ansible-smoke'
stat -c '%i %Y' marker > marker-before
ansible-playbook -i localhost, -e "marker_path=$lab/marker" play.yml | tee pass-2.log
grep -E 'changed=0 .*failed=0' pass-2.log
stat -c '%i %Y' marker | cmp marker-before -
echo "PASS: Terraform and IaC Stack retained; Ansible and SSM plugin installed; local repeat is a no-op."

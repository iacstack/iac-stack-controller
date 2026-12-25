#!/bin/bash
set -euo pipefail
private=$(mktemp -d /tmp/ansible-inputs.XXXXXXXX)
trap 'rm -f "$private/vars.json"; rmdir "$private"' EXIT
iacstack intent read | python /lab/project_inputs.py "$private/vars.json"
iacstack resolve --reference "$LAB_REVISION" --binding "kind:argo-workflows/ansible-nginx-page"
env -u INTENT ansible-playbook -i localhost, /lab/playbook.yaml --extra-vars "@$private/vars.json"
case "$(cat /tmp/ansible-outcome)" in
  create) echo "ANSIBLE_LAB_OUTCOME=create"; iacstack result --outcome Verified ;;
  repair) echo "ANSIBLE_LAB_OUTCOME=repair"; iacstack result --outcome Verified ;;
  noop) echo "ANSIBLE_LAB_OUTCOME=noop"; iacstack result --outcome NoChanges ;;
  *) echo "Ansible outcome missing or unexpected" >&2; exit 2 ;;
esac

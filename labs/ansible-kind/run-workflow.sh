#!/bin/bash
set -euo pipefail
iacstack intent read | python -c '
import json, os, sys
data = json.load(sys.stdin)["intent"]
if (data["stack"], data["namespace"], data["operation"]) != ("ansible-nginx", "platform-system", "apply"):
    sys.exit("Unexpected stack or operation for the lab")
source = data["sourceRef"]
if (source["repository"], source["path"], source.get("version")) != (
    "https://github.com/iacstack/iac-stack-controller.git", "labs/ansible-kind", os.environ["LAB_REVISION"]
):
    sys.exit("Intent does not match the fixture shipped in this image")
'
iacstack resolve --reference "$LAB_REVISION" --binding "kind:argo-workflows/ansible-nginx-page"
ansible-playbook -i localhost, /lab/playbook.yaml
case "$(cat /tmp/ansible-outcome)" in
  create) echo "ANSIBLE_LAB_OUTCOME=create"; iacstack result --outcome Verified ;;
  repair) echo "ANSIBLE_LAB_OUTCOME=repair"; iacstack result --outcome Verified ;;
  noop) echo "ANSIBLE_LAB_OUTCOME=noop"; iacstack result --outcome NoChanges ;;
  *) echo "Ansible outcome missing or unexpected" >&2; exit 2 ;;
esac

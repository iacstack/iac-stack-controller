#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
source "$lib/../runner/context.sh"
[[ "$operation" == apply && "$version" =~ ^[0-9a-f]{40}$ ]]
binding="pvc:$TARGET_PVC"
[[ -z "$previous" || "$previous" == "$binding" ]]
# Namespace inputs so the caller cannot replace Ansible connection variables.
jq -e '{inputs:(.intent.inputs // {})}' <<< "$intent" > /tmp/vars.json
export ANSIBLE_CONFIG=/tmp/ansible.cfg
printf "[defaults]\n" > "$ANSIBLE_CONFIG"
play=(ansible-playbook -i localhost, -c local -e @/tmp/vars.json playbook.yml)
check_project() {
  check_revision
  cd "$source_dir"
  "${play[@]}" --syntax-check
  "${play[@]}" --check
  jq -e 'type == "object" and (.changed | type == "boolean")' /tmp/review.json >/dev/null
  # Compare a deterministic, project-supplied summary. Never publish raw Ansible logs.
  jq -Sc . /tmp/review.json > /tmp/check.json
  digest=$(sha256sum /tmp/check.json)
  token=$(printf '%s\n' "${digest%% *}" "$revision" "$binding" "$intent_hash" ansible |
    sha256sum | cut -d ' ' -f1)
}

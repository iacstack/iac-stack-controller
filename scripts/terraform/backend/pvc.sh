#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
root="/state/$namespace/$stack"
owner="$root/owner"
if [[ "$phase" == plan && ! -e "$owner" ]]; then
  [[ "$operation" == apply && -z "$previous" ]]
  mkdir -p "$root/$stack_uid"
  (set -C; printf '%s %s\n' "$stack_uid" "$(cat /proc/sys/kernel/random/uuid)" > "$owner")
fi
read -r saved_uid volume_id < "$owner"
[[ "$saved_uid" == "$stack_uid" && "$volume_id" =~ ^[a-f0-9-]{36}$ ]]
state="$root/$stack_uid/terraform.tfstate"
binding="pvc:$STATE_PVC/$namespace/$stack/$stack_uid/$volume_id"

if [[ "$operation" == destroy ]]; then
  [[ -s "$state" ]]
fi
init_args=("-backend-config=path=$state")

# The volume name comes from the deployment. Every intent input belongs to the module.
jq -e '.intent.inputs // {} | objects' <<< "$intent" > /tmp/inputs.json
plan_args+=(-var-file=/tmp/inputs.json)

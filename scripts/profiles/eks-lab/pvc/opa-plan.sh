#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
intent=$(iacstack intent read)
repo=https://github.com/iacstack/iac-stack-controller.git
module=website/static/examples/eks-lab/terraform/pvc-security-group
revision=8066f4d95788f123340573ea6a6625a5b0f03921
stack_uid=$(jq -er '.intent.uid | select(test("^[a-f0-9-]{36}$"))' <<< "$intent")
operation=$(jq -er '.intent.operation' <<< "$intent")
jq -e --arg repo "$repo" --arg module "$module" --arg sha "$revision" '
  .intent.namespace == "platform-system" and .intent.stack == "manual-approval-security-group" and
  (.intent.operation == "apply" or .intent.operation == "destroy") and .intent.sourceRef.repository == $repo and
  .intent.sourceRef.path == $module and .intent.sourceRef.version == $sha and
  ((.pinnedReference // "") | . == "" or . == $sha)' <<< "$intent" >/dev/null
intent_hash=$(jq -er '.intentHash' <<< "$intent")
[[ "$(jq -er '.intent.inputs.vpc_id' <<< "$intent")" == "$TF_VAR_vpc_id" ]]
root=/state/platform-system/manual-approval-security-group
owner="$root/owner"
if [[ ! -e "$owner" ]]; then
  [[ "$operation" == apply && -z "$(jq -r '.binding // empty' <<< "$intent")" ]]
  mkdir -p "$root/$stack_uid"
  (set -C; printf '%s %s\n' "$stack_uid" "$(cat /proc/sys/kernel/random/uuid)" > "$owner")
fi
read -r saved_uid volume_id < "$owner"
[[ "$saved_uid" == "$stack_uid" && "$volume_id" =~ ^[a-f0-9-]{36}$ ]]
state="$root/$stack_uid/terraform.tfstate"
binding="pvc:argo-workflows/iacstack-manual-sg-state/platform-system/manual-approval-security-group/$stack_uid/$volume_id"
plan_args=()
if [[ "$operation" == destroy ]]; then
  [[ -s "$state" ]]
  plan_args+=(-destroy)
fi
previous=$(jq -r '.binding // empty' <<< "$intent")
[[ -z "$previous" || "$previous" == "$binding" ]]
plan_token() {
  local digest
  digest=$(sha256sum /workspace/change.plan)
  printf '%s\n' "${digest%% *}" "$revision" "$binding" "$intent_hash" terraform | sha256sum | cut -d ' ' -f1
}
git init -q /workspace/source
git -C /workspace/source sparse-checkout set "$module" website/static/examples/consumer/policies
git -C /workspace/source fetch -q --depth 1 "$repo" "$revision"
git -C /workspace/source checkout -q --detach FETCH_HEAD
[[ "$(git -C /workspace/source rev-parse HEAD)" == "$revision" ]]
iacstack resolve --reference "$revision" --binding "$binding"
cd "/workspace/source/$module"
terraform init -input=false -backend-config="path=$state"
terraform validate
status=0
terraform plan -input=false -lock-timeout=30s -no-color -detailed-exitcode "${plan_args[@]}" -out=/workspace/change.plan >/dev/null || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
plan_token > /tmp/plan-token
# Keep identical bytes in the Argo parameter and the file used for the review digest.
text=$(terraform show -no-color /workspace/change.plan |
  sed -E 's/[0-9]{12}/[account]/g; s/(vpc|sg)-[0-9a-f]{8,17}/[network-id]/g')
[[ -n "$text" && ${#text} -lt 12000 ]]
printf '%s' "$text" > /workspace/review.txt
restriction=$(jq -er '.intent.inputs | if has("policy") then .policy | select(. == "deny") else "default" end' <<< "$intent")
terraform show -json /workspace/change.plan |
  jq -e --arg op "$operation" --arg veto "$restriction" --argjson code "$status" '
    [.resource_changes[]? | select(.change.actions != ["read"] and .change.actions != ["no-op"])] as $changes |
    $changes[0] as $r |
    $r.change as $c |
    {
      operation: $op,
      plan_exit: $code,
      deletes: ([$changes[] | select(.change.actions | index("delete"))] | length),
      mode: (
        if $veto == "deny" then "deny"
        elif $op == "destroy" then "manual"
        elif $code == 0 and ($changes | length) == 0 then "manual"
        elif ($changes | length) != 1 then "deny"
        elif $r.type != "aws_security_group" or
             $c.after.name != "iacstack-lab-manual-sg" or
             $c.after.tags.Project != "iacstack-lab" or
             $c.after.tags.Purpose != "aws-sg-validation" then "deny"
        elif $c.actions == ["update"] and
             ($c.before | del(.tags, .tags_all)) == ($c.after | del(.tags, .tags_all)) and
             ($c.before.tags | del(.Purpose)) == ($c.after.tags | del(.Purpose)) and
             ($c.before.tags_all | del(.Purpose)) == ($c.after.tags_all | del(.Purpose)) and
             $c.before.tags.Purpose != $c.after.tags.Purpose and
             ([$c.after_unknown | .. | booleans | select(.)] | length) == 0 then "auto"
        else "manual" end
      )
    }' > /workspace/policy-input.json

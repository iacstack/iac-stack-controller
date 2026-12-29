#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
intent=$(iacstack intent read)
repo=https://github.com/iacstack/iac-stack-controller.git
module=website/static/examples/kind-lab/pvc-module
revision=8066f4d95788f123340573ea6a6625a5b0f03921
stack_uid=$(jq -er '.intent.uid | select(test("^[a-f0-9-]{36}$"))' <<< "$intent")
operation=$(jq -er '.intent.operation' <<< "$intent")
jq -e --arg repo "$repo" --arg module "$module" --arg sha "$revision" '
  .intent.namespace == "platform-system" and .intent.stack == "hello-stack" and
  (.intent.operation == "apply" or .intent.operation == "destroy") and .intent.sourceRef.repository == $repo and
  .intent.sourceRef.path == $module and .intent.sourceRef.version == $sha and
  ((.pinnedReference // "") | . == "" or . == $sha)' <<< "$intent" >/dev/null
intent_hash=$(jq -er '.intentHash' <<< "$intent")
message=$(jq -er '.intent.inputs.message | strings | select(test("^[A-Za-z0-9 ._-]{1,80}$"))' <<< "$intent")
export TF_VAR_stack_name=hello-stack TF_VAR_message="$message"
root=/state/platform-system/hello-stack
owner="$root/owner"
if [[ ! -e "$owner" ]]; then
  [[ "$operation" == apply && -z "$(jq -r '.binding // empty' <<< "$intent")" ]]
  mkdir -p "$root/$stack_uid"
  (set -C; printf '%s %s\n' "$stack_uid" "$(cat /proc/sys/kernel/random/uuid)" > "$owner")
fi
read -r saved_uid volume_id < "$owner"
[[ "$saved_uid" == "$stack_uid" && "$volume_id" =~ ^[a-f0-9-]{36}$ ]]
state="$root/$stack_uid/terraform.tfstate"
binding="pvc:argo-workflows/iacstack-kind-state/platform-system/hello-stack/$stack_uid/$volume_id"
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
  printf '%s\n' "${digest%% *}" "$revision" "$binding" "$intent_hash" tofu | sha256sum | cut -d ' ' -f1
}
git init -q /workspace/source
git -C /workspace/source sparse-checkout set "$module" website/static/examples/consumer/policies
git -C /workspace/source fetch -q --depth 1 "$repo" "$revision"
git -C /workspace/source checkout -q --detach FETCH_HEAD
[[ "$(git -C /workspace/source rev-parse HEAD)" == "$revision" ]]
iacstack resolve --reference "$revision" --binding "$binding"
cd "/workspace/source/$module"
tofu init -input=false -backend-config="path=$state"
tofu validate
status=0
tofu plan -input=false -lock-timeout=30s -no-color -detailed-exitcode "${plan_args[@]}" -out=/workspace/change.plan || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
plan_token > /tmp/plan-token
# Keep identical bytes in the Argo parameter and the file used for the review digest.
text=$(tofu show -no-color /workspace/change.plan)
[[ -n "$text" && ${#text} -lt 12000 ]]
printf '%s' "$text" > /workspace/review.txt
restriction=$(jq -er '.intent.inputs | if has("policy") then .policy | select(. == "deny") else "default" end' <<< "$intent")
tofu show -json /workspace/change.plan |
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
        elif $r.address != "kubernetes_service_account_v1.example" or
             $c.after.metadata[0].name != "hello-stack" or
             $c.after.metadata[0].namespace != "iacstack-quickstart" or
             $c.after.automount_service_account_token != false then "deny"
        elif $c.actions == ["create"] and $c.after.metadata[0].annotations.message == "Hello from Kind" then "auto"
        else "manual" end
      )
    }' > /workspace/policy-input.json

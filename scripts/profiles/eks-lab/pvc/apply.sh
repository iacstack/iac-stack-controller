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
cd "/workspace/source/$module"
[[ "$(git -C /workspace/source rev-parse HEAD)" == "$revision" ]]
[[ "$(plan_token)" == "$TOKEN" ]]
iacstack authorization claim --token "$TOKEN" --timeout 30s
terraform apply -lock-timeout=30s -input=false -no-color /workspace/change.plan
terraform plan -input=false -lock-timeout=30s -no-color -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified

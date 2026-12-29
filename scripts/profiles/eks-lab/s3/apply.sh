#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
cp -R /tmp/s3-workspace/. /workspace/
intent="$(iacstack intent read)"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
version="$(jq -er '.intent.sourceRef.version' <<<"$intent")"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
[[ "$repository" == https://github.com/terraform-aws-modules/terraform-aws-security-group.git ]]
[[ "$module" == "examples/complete" ]]
[[ "$stack" == manual-approval-security-group ]]
[[ "$(jq -er .intent.namespace <<< "$intent")" == platform-system ]]
[[ "$operation" == apply || "$operation" == destroy ]]
[[ "$IAC_ENGINE" == tofu || "$IAC_ENGINE" == terraform ]]
binding="s3://${LAB_BUCKET}/states/$stack/terraform.tfstate"
existing="$(jq -r '.binding // empty' <<<"$intent")"
[[ -z "$existing" || "$existing" == "$binding" ]]
pinned="$(jq -r '.pinnedReference // empty' <<<"$intent")"
vpc_id="$(jq -er '.intent.inputs.vpc_id | strings | select(length > 0)' <<<"$intent")"
if [[ "$vpc_id" != "${LAB_EXPECTED_VPC}" ]]; then
  printf '%s\n' 'spec.inputs.vpc_id must match the sandbox VPC configured for this workflow.' >&2
  exit 1
fi
export TF_VAR_account_id=${LAB_EXPECTED_ACCOUNT} TF_VAR_region="$LAB_AWS_REGION" TF_VAR_vpc_id="$vpc_id"
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi
token() {
  printf '%s\n' "$(sha256sum /workspace/change.plan | cut -d ' ' -f1)" "$revision" "$binding" "$intent_hash" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1
}
mkdir -p /workspace/source/.iacstack-root
cd /workspace/source/.iacstack-root
revision="$(git -c safe.directory=/workspace/source -C /workspace/source rev-parse HEAD)"
[[ "$revision" == c0d92f59e818140e025e33d1765e57787eb77e22 ]]
[[ -z "$pinned" || "$revision" == "$pinned" ]]
[[ "$(token)" == "$TOKEN" ]]
"$IAC_ENGINE" init -input=false -backend-config=bucket=${LAB_BUCKET} "-backend-config=key=states/$stack/terraform.tfstate" "-backend-config=region=$LAB_AWS_REGION" -backend-config=encrypt=true -backend-config=use_lockfile=true
iacstack authorization claim --token "$TOKEN" --timeout 30s
"$IAC_ENGINE" apply -input=false /workspace/change.plan
"$IAC_ENGINE" plan -input=false -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified

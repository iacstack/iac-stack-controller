#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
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
if [[ -n "$pinned" ]]; then
  [[ "$pinned" =~ ^[0-9a-f]{40}$ ]]
  ref="$pinned"
else
  [[ "$version" == v4.13.0 ]]
  ref="refs/tags/$version"
  git check-ref-format "$ref"
fi
[[ "$version" == v4.13.0 ]]
git init -q /workspace/source
git -C /workspace/source fetch -q --depth=1 "$repository" "$ref"
git -C /workspace/source checkout -q --detach FETCH_HEAD
revision="$(git -c safe.directory=/workspace/source -C /workspace/source rev-parse HEAD)"
[[ "$revision" == c0d92f59e818140e025e33d1765e57787eb77e22 ]]
mkdir -p /workspace/source/.iacstack-root
cd /workspace/source/.iacstack-root
lab_ref=cf03c988831ea640e7a9899b109e499ba6b5aa9a
git init -q /tmp/lab
git -C /tmp/lab fetch -q --depth=1 https://github.com/iacstack/iac-stack-controller.git "$lab_ref"
git -C /tmp/lab sparse-checkout set website/static/examples/eks-lab/terraform/security-group
git -C /tmp/lab checkout -q --detach FETCH_HEAD
[[ "$(git -C /tmp/lab rev-parse HEAD)" == "$lab_ref" ]]
cp /tmp/lab/website/static/examples/eks-lab/terraform/security-group/main.tf main.tf
sed -i s/iacstack-lab-sg/iacstack-lab-manual-sg/g main.tf
"$IAC_ENGINE" init -input=false -backend=false
"$IAC_ENGINE" validate
rm -rf .terraform

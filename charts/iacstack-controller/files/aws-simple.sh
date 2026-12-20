#!/usr/bin/env bash
set -euo pipefail
umask 077
export TF_IN_AUTOMATION=1
case "${AWS_SIMPLE_APPROVAL:-Reject}" in
  Approve) ;;
  *) iacstack result --outcome Blocked; exit 0 ;;
esac
: "${AWS_SIMPLE_STATE_BUCKET:?Configure the existing backend bucket}"
: "${AWS_SIMPLE_STATE_REGION:?Configure the backend region}"
: "${AWS_SIMPLE_STATE_PREFIX:?Configure a dedicated state prefix for this lab}"
request="$(iacstack intent read)"
repo="$(jq -er '.intent.sourceRef.repository' <<<"$request")"
module="$(jq -er '.intent.sourceRef.path' <<<"$request")"
version="$(jq -er '.intent.sourceRef.version' <<<"$request")"
namespace="$(jq -er '.intent.namespace' <<<"$request")"
stack="$(jq -er '.intent.stack' <<<"$request")"
operation="$(jq -er '.intent.operation' <<<"$request")"
pinned="$(jq -r '.pinnedReference // empty' <<<"$request")"

[[ "$repo" == https://github.com/iacstack/iac-stack-controller.git ]]
[[ "$module" == website/static/examples/aws-simple/module ]]
[[ "$AWS_SIMPLE_STATE_PREFIX" =~ ^[a-zA-Z0-9][a-zA-Z0-9/_-]*$ ]]
if [[ -n "$pinned" ]]; then
  [[ "$pinned" =~ ^[0-9a-f]{40}$ ]]
  ref="$pinned"
elif [[ "$version" =~ ^[0-9a-f]{40}$ ]]; then
  ref="$version"
else
  [[ "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.-]+)?$ ]]
  ref="refs/tags/$version"
fi

work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
git init -q "$work/source"
git -C "$work/source" fetch --quiet --depth=1 -- "$repo" "$ref"
git -C "$work/source" checkout -q --detach FETCH_HEAD
revision="$(git -C "$work/source" rev-parse HEAD)"
if [[ "$ref" =~ ^[0-9a-f]{40}$ ]]; then
  [[ "$revision" == "$ref" ]]
fi
state_key="${AWS_SIMPLE_STATE_PREFIX%/}/$namespace/$stack/terraform.tfstate"
binding="$(printf 's3://%s/%s' "$AWS_SIMPLE_STATE_BUCKET" "$state_key" | sha256sum | cut -d' ' -f1)"
iacstack resolve --reference "$revision" --binding "aws-simple:$binding"

cd "$work/source/$module"
jq -e '.intent.inputs | {name,region,ami_id,subnet_id} +
       (if .instance_type then {instance_type} else {} end) |
       if (has("name") and has("region") and has("ami_id") and has("subnet_id") and
           all(.[]; type == "string" and length > 0)) then . else error("missing EC2 inputs") end' \
       <<<"$request" > "$work/inputs.tfvars.json"

terraform init -input=false -no-color \
  "-backend-config=bucket=$AWS_SIMPLE_STATE_BUCKET" \
  "-backend-config=region=$AWS_SIMPLE_STATE_REGION" \
  "-backend-config=key=$state_key"
terraform validate -no-color

args=()
case "$operation" in
  apply) ;;
  destroy) args+=(-destroy) ;;
  *) exit 2 ;;
esac
status=0
terraform plan -input=false -no-color -lock-timeout=60s -detailed-exitcode \
  -var-file="$work/inputs.tfvars.json" -out="$work/change.plan" "${args[@]}" || status=$?
if [[ "$status" == 0 && "$operation" == apply ]]; then
  iacstack result --outcome NoChanges
  exit 0
fi
[[ "$status" == 0 || "$status" == 2 ]]
terraform apply -input=false -no-color -lock-timeout=60s "$work/change.plan"
terraform plan -input=false -no-color -lock-timeout=60s -detailed-exitcode \
  -var-file="$work/inputs.tfvars.json" "${args[@]}"
if [[ "$operation" == apply ]]; then
  terraform output -raw instance_id
  printf '\n'
fi
iacstack result --outcome Verified

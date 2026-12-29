#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
[[ "$version" =~ ^[0-9a-f]{40}$ ]]
# Use only Pod Identity. The role is associated with the execution ServiceAccount.
test -n "${AWS_CONTAINER_CREDENTIALS_FULL_URI:-}"
test -s "${AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE:-/dev/null}"
export AWS_EC2_METADATA_DISABLED=true
bucket=$(jq -er '.intent.inputs.state_bucket' <<< "$intent")
account=$(jq -er '.intent.inputs.account_id' <<< "$intent")
region=$(jq -er '.intent.inputs.region' <<< "$intent")
[[ "$bucket" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]]
[[ "$account" =~ ^[0-9]{12}$ && "$region" =~ ^[a-z][a-z]-[a-z0-9-]+-[0-9]+$ && "$region" == "${AWS_REGION:-$region}" ]]
key="states/$namespace/$stack/$stack_uid/terraform.tfstate"
binding="s3://$bucket/$key"
jq -e '.intent.inputs | del(.state_bucket)' <<< "$intent" > /tmp/inputs.json
plan_args+=(-var-file=/tmp/inputs.json)
init_args=(-lockfile=readonly "-backend-config=bucket=$bucket" "-backend-config=key=$key"
  "-backend-config=region=$region" "-backend-config=allowed_account_ids=[\"$account\"]"
  -backend-config=encrypt=true -backend-config=use_lockfile=true)

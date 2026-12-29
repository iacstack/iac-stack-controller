#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
intent=$(iacstack intent read)
namespace=$(jq -er '.intent.namespace' <<< "$intent")
stack=$(jq -er '.intent.stack' <<< "$intent")
stack_uid=$(jq -er '.intent.uid' <<< "$intent")
module=$(jq -er '.intent.sourceRef.path' <<< "$intent")
operation=$(jq -er '.intent.operation' <<< "$intent")
intent_hash=$(jq -er '.intentHash' <<< "$intent")
[[ "$namespace" =~ ^[a-z0-9][-a-z0-9]*$ && "$stack" =~ ^[a-z0-9][-a-z0-9.]*$ ]]
[[ "$stack_uid" =~ ^[a-f0-9-]{36}$ && "$operation" =~ ^(apply|destroy)$ ]]
repo=$(jq -er '.intent.sourceRef.repository' <<< "$intent")
version=$(jq -er '.intent.sourceRef.version // "latest"' <<< "$intent")
pinned=$(jq -r '.pinnedReference // ""' <<< "$intent")
[[ "$repo" =~ ^https://[a-zA-Z0-9.-]+/[a-zA-Z0-9_./-]+$ ]]
[[ "$version" == latest || "$version" =~ ^[0-9a-f]{40}$ ]]
[[ -z "$pinned" || "$pinned" =~ ^[0-9a-f]{40}$ ]]
[[ "$module" =~ ^[a-zA-Z0-9_][-a-zA-Z0-9_.]*(/[a-zA-Z0-9_][-a-zA-Z0-9_.]*)*$ ]]
source_dir="$WORK_DIR/source/$module"
previous=$(jq -r '.binding // empty' <<< "$intent")
plan_args=()
if [[ "$operation" == destroy ]]; then
  plan_args+=(-destroy)
fi
case "$BACKEND" in
  pvc|s3) source "$lib/backend/$BACKEND.sh" ;;
  *) echo 'Unknown Terraform backend' >&2; exit 1 ;;
esac
[[ -z "$previous" || "$previous" == "$binding" ]]

check_revision() {
  revision=$(git -C "$WORK_DIR/source" rev-parse HEAD)
  [[ "$revision" =~ ^[0-9a-f]{40}$ ]]
  [[ "$version" == latest || "$version" == "$revision" ]]
  [[ -z "$pinned" || "$pinned" == "$revision" ]]
  [[ "$(realpath -e "$source_dir")" == "$source_dir" ]]
  git -C "$WORK_DIR/source" diff --quiet HEAD -- "$module"
}

plan_token() {
  local digest
  digest=$(sha256sum "$WORK_DIR/change.plan")
  printf '%s\n' "${digest%% *}" "$revision" "$binding" "$intent_hash" terraform | sha256sum | cut -d ' ' -f1
}

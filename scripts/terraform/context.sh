#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
source "$lib/../runner/context.sh"
plan_args=()
if [[ "$operation" == destroy ]]; then
  plan_args+=(-destroy)
fi
case "$BACKEND" in
  pvc|s3) source "$lib/backend/$BACKEND.sh" ;;
  *) echo 'Unknown Terraform backend' >&2; exit 1 ;;
esac
[[ -z "$previous" || "$previous" == "$binding" ]]

plan_token() {
  local digest
  digest=$(sha256sum "$WORK_DIR/change.plan")
  printf '%s\n' "${digest%% *}" "$revision" "$binding" "$intent_hash" terraform | sha256sum | cut -d ' ' -f1
}

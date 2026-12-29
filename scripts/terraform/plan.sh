#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Sourced by a review adapter. Return the detailed exit code and saved plan token.
phase=plan
source "$lib/context.sh"
source "$lib/../runner/checkout.sh"
cd "$source_dir"
source "$lib/validate.sh"
status=0
terraform plan -input=false -lock-timeout=30s -no-color -detailed-exitcode "${plan_args[@]}" \
  -out="$WORK_DIR/change.plan" || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
token=$(plan_token)

review_text() {
  terraform show -no-color "$WORK_DIR/change.plan"
}

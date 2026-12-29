#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lib=$(cd "$(dirname "$0")" && pwd)
phase=apply
source "$lib/context.sh"
check_revision
cd "$source_dir"
[[ "$(plan_token)" == "$TOKEN" ]]
iacstack authorization claim --token "$TOKEN" --timeout 30s
terraform apply -lock-timeout=30s -input=false -no-color "$WORK_DIR/change.plan"
terraform plan -input=false -lock-timeout=30s -no-color -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified
if [[ -n "${RESULT_PATH:-}" ]]; then
  cp /tmp/execution-result "$RESULT_PATH"
fi

#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lib=$(cd "$(dirname "$0")" && pwd)
source "$lib/context.sh"
check_project
[[ "$token" == "$TOKEN" ]]
jq -e '.changed' /tmp/check.json >/dev/null
iacstack authorization claim --token "$TOKEN" --timeout 30s
"${play[@]}"
check_project
jq -e '.changed == false' /tmp/check.json >/dev/null
iacstack execution result --outcome Verified
if [[ -n "${RESULT_PATH:-}" ]]; then
  cp /tmp/execution-result "$RESULT_PATH"
fi

#!/usr/bin/env bash
set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/runtime.sh"

# Use the saved plan for review; require a change ticket only if configured.
fields=()
if [[ "${REQUIRE_CHG:-false}" == true ]]; then fields+=(--require chg); fi
iacstack approval request --plan-id "$PLAN_ID" --artifact plan-review-text --ttl "$APPROVAL_TTL" "${fields[@]}"

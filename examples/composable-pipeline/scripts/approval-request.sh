#!/usr/bin/env bash
# Publishes a human approval request tied to the exact saved plan.

set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"

# Use the saved plan for review; require a change ticket only if configured.
fields=()
if [[ "${REQUIRE_CHG:-false}" == true ]]; then fields+=(--require chg); fi
iacstack approval request --plan-id "$PLAN_ID" --artifact plan-review-text --ttl "$APPROVAL_TTL" "${fields[@]}"

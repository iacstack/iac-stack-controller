#!/usr/bin/env bash
# Test-only: bind managed review to the original fixture's exact saved-plan hash.
set -euo pipefail
umask 077
: "${INTENT:?}" "${WORKFLOW:?}" "${IACSTACK_WORKFLOW_UID:?}" "${PLAN_HASH:?}"
[[ "$PLAN_HASH" =~ ^[0-9a-f]{64}$ ]]
iacstack approval request --plan-id "$PLAN_HASH" --artifact plan-review --ttl 15m

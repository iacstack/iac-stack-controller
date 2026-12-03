#!/usr/bin/env bash
# Stops blocked runs and authorizes eligible plans before Apply.

set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"

# Clear the outputs first: stopping here must not release Apply.
printf '%s\n' none >/tmp/apply-request
: >/tmp/authorization-request
: >/tmp/execution-result
# Stop on no change, policy denial, or missing approval.
case "$DECISION" in
  NoChanges) iacstack result --outcome NoChanges; exit 0 ;;
  Deny) iacstack result --outcome Blocked --reason PolicyDenied; exit 0 ;;
  RequireApproval)
    if [[ "$APPROVAL" != Approve ]]; then
      iacstack result --outcome Blocked --reason ApprovalRejected
      exit 0
    fi ;;
  AutoApply) ;;
  *) exit 2 ;;
esac
# Request execution authorization only after the decision permits Apply.
if [[ "$AUTHORIZATION_ENABLED" == true ]]; then
  iacstack authorization request --token "$TOKEN"
fi
printf '%s\n' "$TOKEN" >/tmp/apply-request

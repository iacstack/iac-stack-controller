#!/usr/bin/env bash
set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/runtime.sh"

printf '%s\n' none >/tmp/apply-request
: >/tmp/authorization-request
: >/tmp/execution-result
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
if [[ "$AUTHORIZATION_ENABLED" == true ]]; then
  iacstack authorization request --token "$TOKEN"
fi
printf '%s\n' "$TOKEN" >/tmp/apply-request

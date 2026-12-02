set -euo pipefail
printf '%s\n' none > /tmp/apply-request
: > /tmp/authorization-request
: > /tmp/execution-result
case "$DECISION" in
  NoChanges) iacstack result --outcome NoChanges; exit 0 ;;
  Deny) iacstack result --outcome Blocked --reason PolicyDenied; exit 0 ;;
  RequireApproval)
    if [[ "$APPROVAL" != Approve ]]; then
      iacstack result --outcome Blocked --reason ApprovalRejected
      exit 0
    fi ;;
  AutoApply) ;;
  *) exit 1 ;;
esac
iacstack authorization request --token "$TOKEN"
printf '%s\n' "$TOKEN" > /tmp/apply-request

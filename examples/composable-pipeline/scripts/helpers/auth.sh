# Provides AWS authentication for Plan and Apply, with optional role chaining.
# Source this in the Plan/Apply pod, never pass credentials as workflow outputs.
authenticate() {
  local first="${ASSUME_ROLE_FIRST:-}" second="${ASSUME_ROLE_SECOND:-}" arn session response key secret token enabled=0
  [[ -n "$first" || -z "$second" ]] || { echo "Role 2 requires role 1" >&2; return 2; }
  [[ -n "$first" ]] || return 0
  [[ $- != *x* ]] || { set +x; enabled=1; }
# Assume the roles in order; the first session is used to assume the second.
  for arn in "$first" "$second"; do
    [[ -n "$arn" ]] || continue
    [[ "$arn" =~ ^arn:aws(-[a-z]+)*:iam::[0-9]{12}:role/[a-zA-Z0-9+=,.@_/-]+$ ]] || return 2
    session="iacstack-${WORKFLOW:0:48}"
    # Stderr remains available for STS errors; successful credentials remain only in process memory.
    response="$(aws sts assume-role --role-arn "$arn" --role-session-name "$session" --duration-seconds 3600 --output json)" || return
    key="$(jq -er '.Credentials.AccessKeyId | strings | select(length>0)' <<<"$response")" || return
    secret="$(jq -er '.Credentials.SecretAccessKey | strings | select(length>0)' <<<"$response")" || return
    token="$(jq -er '.Credentials.SessionToken | strings | select(length>0)' <<<"$response")" || return
    export AWS_ACCESS_KEY_ID="$key" AWS_SECRET_ACCESS_KEY="$secret" AWS_SESSION_TOKEN="$token"
  done
  # Leave tracing disabled if it was enabled: later tools inherit the credentials.
  if ((enabled)); then echo "Shell tracing disabled for credentialed stages" >&2; fi
}

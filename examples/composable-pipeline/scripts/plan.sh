#!/usr/bin/env bash
# Creates one saved plan and produces any review artifacts enabled by the workflow.

set -euo pipefail
umask 077
# A typo must not silently switch a managed workflow to native approval.
case "${APPROVAL_MODE:-native}" in
  native) ;;
  managed)
    [[ "${PUBLISH_REVIEW:-false}" == true ]] ||
      { echo "Managed approval requires a saved review artifact" >&2; exit 2; }
    ;;
  *) echo "Unknown approval mode" >&2; exit 2 ;;
esac
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"
source "$script_dir/helpers/auth.sh"

# Reuse the same checked-out commit and open this stack’s state backend.
authenticate
cd "$work_module_dir"
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
iacstack resolve --reference "$reference" --binding "$binding"
init_backend
# Save one binary plan. Exit 0 means no changes; 2 means changes found.
status=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out="$plan" "${plan_args[@]}" || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
printf '%s\n' "$status" > /tmp/plan-exit
plan_token > /tmp/plan-token
# Publish only the review formats enabled by the workflow.
if [[ "${PUBLISH_REVIEW:-false}" == true ]]; then
  umask 077
  "$IAC_ENGINE" show -no-color "$plan" > /tmp/plan.txt
fi
if [[ "${REPORT_ENABLED:-false}" == true ]]; then
  "$IAC_ENGINE" show -json "$plan" | iacstack report plan --output /tmp/plan.html
fi
# Pass only managed changes to OPA and group them by resource type.
if [[ "${POLICY_ENABLED:-false}" == true ]]; then
  "$IAC_ENGINE" show -json "$plan" | jq -ce --arg op "$operation" --argjson code "$status" --argjson profiles "$POLICY_PROFILES" '
    if ((.format_version // "") | test("^1\\.[0-9]+$")) and (.errored != true) then
      [.resource_changes[]? | select(.mode == "managed" and .change.actions != ["no-op"])] as $changes |
      {operation:$op,exitCode:$code,profiles:$profiles,changes:$changes,
       byType:($changes|group_by(.type)|map({key:.[0].type,value:.})|from_entries)}
    else error("unsupported or errored plan") end
  ' > /workspace/policy-input.json
fi

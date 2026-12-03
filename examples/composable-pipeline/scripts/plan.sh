#!/usr/bin/env bash
set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/runtime.sh"
source "$script_dir/auth.sh"

authenticate
cd "$source_dir/$module"
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
iacstack resolve --reference "$reference" --binding "$binding"
"$IAC_ENGINE" init -input=false "-backend-config=secret_suffix=$stack"
status=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out="$plan" "${plan_args[@]}" || status=$?
[[ "$status" == 0 || "$status" == 2 ]]
printf '%s\n' "$status" > /tmp/plan-exit
plan_token > /tmp/plan-token
if [[ "${PUBLISH_REVIEW:-false}" == true ]]; then
  umask 077
  "$IAC_ENGINE" show -no-color "$plan" > /tmp/plan.txt
fi
if [[ "${REPORT_ENABLED:-false}" == true ]]; then
  "$IAC_ENGINE" show -json "$plan" | iacstack report plan --output /tmp/plan.html
fi
if [[ "${POLICY_ENABLED:-false}" == true ]]; then
  "$IAC_ENGINE" show -json "$plan" | jq -ce --arg op "$operation" --argjson code "$status" --argjson profiles "$POLICY_PROFILES" '
    if ((.format_version // "") | test("^1\\.[0-9]+$")) and (.errored != true) then
      [.resource_changes[]? | select(.mode == "managed" and .change.actions != ["no-op"])] as $changes |
      {operation:$op,exitCode:$code,profiles:$profiles,changes:$changes,
       byType:($changes|group_by(.type)|map({key:.[0].type,value:.})|from_entries)}
    else error("unsupported or errored plan") end
  ' > /workspace/policy-input.json
fi

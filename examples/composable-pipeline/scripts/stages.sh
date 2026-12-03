#!/usr/bin/env bash
set -euo pipefail
umask 077
stage="${1:?stage}"
source /lab/scripts/auth.sh
intent="$(iacstack intent read)"
stack="$(jq -er '.intent.stack' <<<"$intent")"
operation="$(jq -er '.intent.operation' <<<"$intent")"
intent_hash="$(jq -er '.intentHash' <<<"$intent")"
repository="$(jq -er '.intent.sourceRef.repository' <<<"$intent")"
module="$(jq -er '.intent.sourceRef.path' <<<"$intent")"
reference="$(jq -er '.pinnedReference // .intent.sourceRef.version' <<<"$intent")"
# This lab deliberately allowlists the source and uses the existing isolated Kind namespace.
[[ "$repository" == https://github.com/iacstack/iac-stack-controller.git ]]
[[ "$module" == website/static/examples/quickstart/module ]]
[[ "$reference" =~ ^[0-9a-f]{40}$ ]]
[[ "$stack" =~ ^compose-[a-z][a-z0-9-]{0,29}$ ]]
[[ "$operation" == apply || "$operation" == destroy ]]
[[ "$IAC_ENGINE" == tofu || "$IAC_ENGINE" == terraform ]]
binding="kind:iacstack-quickstart/$stack"
existing="$(jq -r '.binding // empty' <<<"$intent")"
[[ -z "$existing" || "$binding" == "$existing" ]]
export TF_VAR_stack_name="$stack"
export TF_VAR_message="$(jq -er '.intent.inputs.message' <<<"$intent")"
source_dir=/workspace/source
plan=/workspace/change.plan
plan_args=()
if [[ "$operation" == destroy ]]; then plan_args+=(-destroy); fi

plan_token() {
  printf '%s\n' "$(sha256sum "$plan" | cut -d ' ' -f1)" "$reference" "$binding" "$intent_hash" "$IAC_ENGINE" |
    sha256sum | cut -d ' ' -f1
}

case "$stage" in
  validate)
    git init -q "$source_dir"
    git -C "$source_dir" fetch -q --depth=1 "$repository" "$reference"
    git -C "$source_dir" checkout -q --detach FETCH_HEAD
    [[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
    cd "$source_dir/$module"
    "$IAC_ENGINE" fmt -check -recursive
    "$IAC_ENGINE" init -backend=false -input=false
    "$IAC_ENGINE" validate
    ;;
  plan)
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
    ;;
  approval-request)
    fields=()
    if [[ "${REQUIRE_CHG:-false}" == true ]]; then fields+=(--require chg); fi
    iacstack approval request --plan-id "$PLAN_ID" --artifact plan-review-text --ttl "$APPROVAL_TTL" "${fields[@]}"
    ;;
  route)
    # Workflow decisions use only server-controlled template parameters and fixed tool outcomes.
    case "$SECURITY_DECISION" in Pass|Block) ;; *) exit 2 ;; esac
    case "$POLICY_DECISION" in AutoApply|RequireApproval|Deny|NoChanges|Error) ;; *) exit 2 ;; esac
    case "$PLAN_EXIT" in 0|2) ;; *) exit 2 ;; esac
    if [[ "$POLICY_DECISION" == Error ]]; then
      echo "Policy evaluation failed" >&2
      exit 1
    elif [[ "$SECURITY_DECISION" == Block || "$POLICY_DECISION" == Deny ]]; then
      decision=Deny
    elif [[ "$PLAN_EXIT" == 0 ]]; then
      decision=NoChanges
    elif [[ "$POLICY_DECISION" == RequireApproval || "$MANUAL" == true ]]; then
      decision=RequireApproval
    elif [[ "$POLICY_DECISION" == AutoApply ]]; then
      decision=AutoApply
    else
      echo "Unexpected no-change decision for a nonempty plan" >&2
      exit 1
    fi
    printf '%s\n' "$decision" >/tmp/decision
    if [[ "$decision" == RequireApproval ]]; then
      iacstack progress --phase Waiting --reason ManualApproval
    else
      iacstack progress --phase Running
    fi
    ;;
  authorize)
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
    ;;
  apply)
    authenticate
    cd "$source_dir/$module"
    [[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
    [[ "$(plan_token)" == "$TOKEN" ]]
    if [[ "$AUTHORIZATION_ENABLED" == true ]]; then
      iacstack authorization claim --token "$TOKEN" --timeout 30s
    fi
    "$IAC_ENGINE" apply -input=false "$plan"
    "$IAC_ENGINE" plan -input=false -detailed-exitcode "${plan_args[@]}"
    iacstack result --outcome Verified
    ;;
  *) exit 2 ;;
esac

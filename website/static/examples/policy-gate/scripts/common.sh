#!/usr/bin/env bash
# Transport and paths shared by the small, visible workflow steps.
set -euo pipefail
umask 077
request=$(iacstack intent read)
stack=$(jq -er .intent.stack <<<"$request")
intent_hash=$(jq -er .intentHash <<<"$request")
[[ "$stack" =~ ^policy-example-(terraform|opentofu)$ ]]
[[ $(jq -r .intent.namespace <<<"$request") == platform-system ]]
[[ $(jq -r .intent.operation <<<"$request") == apply ]]
[[ "$IAC_ENGINE" == terraform || "$IAC_ENGINE" == tofu ]]
[[ $(jq -r .intent.sourceRef.repository <<<"$request") == https://github.com/iacstack/iac-stack-controller.git ]]
[[ $(jq -r .intent.sourceRef.path <<<"$request") == website/static/examples/policy-gate/module ]]
[[ $(jq -r .intent.sourceRef.version <<<"$request") == "$IACSTACK_SOURCE_REVISION" ]]
pin=$(jq -r '.pinnedReference // empty' <<<"$request")
[[ -z "$pin" || "$pin" == "$IACSTACK_SOURCE_REVISION" ]]
hash_file() { sha256sum "$1" | cut -d ' ' -f1; }
target=$(printf '%s\n' "$(hash_file /var/run/secrets/kubernetes.io/serviceaccount/ca.crt)" iac-policy-state infrastructure "$stack" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1)
binding="kubernetes:$target"
previous=$(jq -r '.binding // empty' <<<"$request")
[[ -z "$previous" || "$previous" == "$binding" ]]
export TF_IN_AUTOMATION=true TF_INPUT=false
export TF_VAR_stack_name="$stack"
TF_VAR_message=$(jq -er '.intent.inputs.message | strings' <<<"$request")
TF_VAR_owner=$(jq -er '.intent.inputs.owner | strings' <<<"$request")
export TF_VAR_message TF_VAR_owner
plan_id() {
  printf '%s\n' "$(hash_file /workspace/change.plan)" "$(hash_file /workspace/plan.json)" \
    "$IACSTACK_SOURCE_REVISION" "$binding" "$intent_hash" "$IAC_ENGINE" | sha256sum | cut -d ' ' -f1
}
diagnostics() {
  action=$(cat /workspace/decision)
  [[ "$action" != Allow ]] || action=AutoApply
  details=(--detail "policyDecision=$action" --detail "policyWorkflowUID=$WORKFLOW_UID")
}

#!/usr/bin/env bash
set -euo pipefail
umask 077
policy_dir=${EKS_POLICY_GATE_DIR:-/lab/policy-gate}
workspace=${EKS_POLICY_GATE_WORKSPACE:-/workspace}
report=$(mktemp)
trap 'rm -f -- "$report"' EXIT
if ! "${EKS_POLICY_GATE_BIN:-/usr/local/bin/iac-policy-gate}" evaluate \
  --plan "$workspace/deployment-plan.json" --format json \
  --config "$policy_dir/pack.yaml" --profile eks-fixture --decision-policy "$policy_dir/advisory.yaml" \
  --deploy-policy "$policy_dir/deploy.rego" --deploy-context "$workspace/deployment-context.json" >"$report"; then
  echo 'Policy Gate evaluation failed; no deploy decision.' >&2
  exit 2
fi
digest() { printf 'sha256:%s' "$(sha256sum "$1" | cut -d ' ' -f1)"; }
# Only translate the enum for the existing workflow; no policy criteria here.
# Never send the report, reason, or plan to Argo's captured stdout.
jq -er --arg plan "$(digest "$workspace/deployment-plan.json")" \
  --arg context "$(digest "$workspace/deployment-context.json")" --arg policy "$(digest "$policy_dir/deploy.rego")" '
  select(.evaluation_status == "completed" and .plan_digest == $plan and
    .deployment_decision.context_digest == $context and .deployment_decision.policy_digest == $policy) |
  .deployment_decision.action |
  if . == "Allow" then "AutoApply"
  elif . == "RequireApproval" or . == "Deny" then .
  else error("invalid deployment action") end' "$report"

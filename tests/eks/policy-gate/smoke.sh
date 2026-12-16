#!/usr/bin/env bash
# Exercise the actual CLI and the Argo adapter without a cluster or AWS.
set -euo pipefail
: "${EKS_POLICY_GATE_BIN:?path to the real, pinned Policy Gate binary}"
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
root=$(mktemp -d)
trap 'rm -rf -- "$root"' EXIT
export EKS_POLICY_GATE_DIR="$PWD/tests/eks/policy-gate" EKS_POLICY_GATE_WORKSPACE="$root"
run_case() {
  local expected=$1 environment=$2 operation=$3 actions=$4 message=$5
  jq -cn --arg environment "$environment" --arg operation "$operation" \
    '{environment:$environment,operation:$operation}' >"$root/deployment-context.json"
  jq -cn --argjson actions "$actions" --arg message "$message" '{
    format_version:"1.2",planned_values:{root_module:{}},resource_changes:[{
      mode:"managed",type:"kubernetes_config_map_v1",address:"kubernetes_config_map_v1.example",
      change:{actions:$actions,after:{data:{message:$message}}}
    }]}' >"$root/deployment-plan.json"
  if [[ "$expected" == error ]]; then
    if bash "$EKS_POLICY_GATE_DIR/evaluate.sh" >"$root/out" 2>"$root/error"; then
      echo 'Expected a failed, non-authorizing evaluation' >&2
      exit 1
    fi
    [[ ! -s "$root/out" ]]
  else
    [[ $(bash "$EKS_POLICY_GATE_DIR/evaluate.sh") == "$expected" ]]
  fi
}
run_case AutoApply uat apply '["create"]' allowed
run_case RequireApproval production apply '["create"]' allowed
run_case Deny uat apply '["create"]' deny-me
run_case Deny production apply '["delete","create"]' deny-me
run_case RequireApproval uat apply '["delete","create"]' allowed
run_case RequireApproval uat apply '["create","delete"]' allowed
run_case RequireApproval uat destroy '["delete"]' allowed
run_case error uat invalid '["create"]' allowed
printf '%s\n' 'Policy Gate/Argo adapter: 8 scenarios passed without AWS.'

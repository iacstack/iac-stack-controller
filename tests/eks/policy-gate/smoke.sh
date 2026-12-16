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
run_case RequireApproval uat apply '["create"]' review-me
run_case RequireApproval production apply '["create"]' allowed
run_case Deny uat apply '["create"]' deny-me
run_case Deny production apply '["delete","create"]' deny-me
run_case RequireApproval uat apply '["delete","create"]' allowed
run_case RequireApproval uat apply '["create","delete"]' allowed
run_case RequireApproval uat destroy '["delete"]' allowed
run_case error uat invalid '["create"]' allowed
# Neither zero findings nor a successful process can authorize an uncovered resource.
jq '.resource_changes[0].type = "terraform_data"' "$root/deployment-plan.json" >"$root/uncovered.json"
mv "$root/uncovered.json" "$root/deployment-plan.json"
printf '%s\n' '{"environment":"uat","operation":"apply"}' >"$root/deployment-context.json"
[[ $(bash "$EKS_POLICY_GATE_DIR/evaluate.sh") == RequireApproval ]]
printf '%s\n' 'not a JSON plan' >"$root/deployment-plan.json"
if bash "$EKS_POLICY_GATE_DIR/evaluate.sh" >"$root/out" 2>"$root/error"; then
  echo 'Malformed plan reached a deploy decision' >&2; exit 1
fi
[[ ! -s "$root/out" ]]
# A large mixed plan must not hide one violation behind hundreds of passes.
jq -cn '{format_version:"1.2",planned_values:{root_module:{}},resource_changes:[
  range(0;300) | {mode:"managed",type:"kubernetes_config_map_v1",address:("kubernetes_config_map_v1.fixture"+tostring),
    change:{actions:["create"],after:{data:{message:(if . == 299 then "deny-me" else "allowed" end)}}}}]}' >"$root/deployment-plan.json"
[[ $(bash "$EKS_POLICY_GATE_DIR/evaluate.sh") == Deny ]]
# A missing planned value is not treated as a passing check.
jq '.resource_changes = [(.resource_changes[0] | .change.after.data = {})]' \
  "$root/deployment-plan.json" >"$root/inconclusive.json"
mv "$root/inconclusive.json" "$root/deployment-plan.json"
[[ $(bash "$EKS_POLICY_GATE_DIR/evaluate.sh") == Deny ]]
printf '%s\n' 'Policy Gate/Argo adapter: 13 scenarios passed without AWS.'

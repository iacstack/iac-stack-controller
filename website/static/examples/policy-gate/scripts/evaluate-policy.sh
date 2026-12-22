#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
printf '{"environment":"development","operation":"apply"}' > /workspace/context.json
# A technical failure stops this step. Exit 0 may still mean Deny or RequireApproval.
iac-policy-gate evaluate --plan /workspace/plan.json \
  --config /opt/policy/policies/policy-gate.yaml --profile configuration \
  --deploy-policy /opt/policy/policies/deploy.rego --deploy-context /workspace/context.json \
  --format json > /workspace/gate-report.json
[[ $(jq -er .plan_digest /workspace/gate-report.json) == "sha256:$(hash_file /workspace/plan.json)" ]]
bash /opt/policy/scripts/read-decision.sh /workspace/gate-report.json > /workspace/decision
cp /workspace/decision /tmp/decision
diagnostics
iacstack progress --phase Running --reason PolicyEvaluated "${details[@]}"
# A short, deliberately published diagnostic. The complete plan stays private.
jq '{deployment_decision,summary}' /workspace/gate-report.json

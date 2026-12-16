#!/usr/bin/env bash
# Verify the real AWS Foundations pack from the pinned checkout without AWS.
set -euo pipefail
: "${EKS_POLICY_GATE_BIN:?path to the real, pinned Policy Gate binary}"
: "${1:?path to the pinned Policy Gate checkout}"
fixture=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
source_dir=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
printf '%s\n' '{"environment":"uat","operation":"apply"}' > "$work/context.json"
"$EKS_POLICY_GATE_BIN" evaluate --format json --profile fsbp-critical \
  --config "$source_dir/policy-gate.aws-fsbp.yaml" --plan "$source_dir/testdata/aws-fsbp/plan.json" \
  --deploy-policy "$fixture/deploy.rego" --deploy-context "$work/context.json" |
  jq -e '
    .evaluation_status == "completed" and .summary.findings_by_severity.critical > 0 and
    any(.findings[]; .rule_id == "RDS.2" and .severity == "critical") and
    .deployment_decision.action == "Deny"
  ' >/dev/null
printf '%s\n' 'Pinned AWS Foundations pack: public RDS finding blocks deployment (offline).'

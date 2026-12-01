#!/usr/bin/env bash
set -euo pipefail
plan_json="${1:?Path to the plan JSON is required}"
report="${2:?Path to the report is required}"

# Consult the report even when findings are advisory. A scan that
# cannot produce its report fails the step rather than passing the gate.
checkov -f "$plan_json" --framework terraform_plan --soft-fail -o json > "$report"
jq -e '.results.failed_checks | type == "array"' "$report" > /dev/null

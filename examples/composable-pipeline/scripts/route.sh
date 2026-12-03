#!/usr/bin/env bash
# Combines the plan, scanner and policy results to choose the next workflow step.

set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"

# Workflow decisions use only server-controlled template parameters and fixed tool outcomes.
case "$SECURITY_DECISION" in Pass|Block) ;; *) exit 2 ;; esac
case "$POLICY_DECISION" in AutoApply|RequireApproval|Deny|NoChanges|Error) ;; *) exit 2 ;; esac
case "$PLAN_EXIT" in 0|2) ;; *) exit 2 ;; esac
# Errors and denials take priority over approval or direct Apply.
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
# Pass the decision to Argo and show the gate state on the stack.
printf '%s\n' "$decision" >/tmp/decision
if [[ "$decision" == RequireApproval ]]; then
  iacstack progress --phase Waiting --reason ManualApproval
else
  iacstack progress --phase Running
fi

set -euo pipefail
if [[ "$DECISION" == RequireApproval ]]; then
  iacstack progress --phase Waiting --reason ManualApproval
else
  iacstack progress --phase Running
fi

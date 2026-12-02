set -euo pipefail
drift_arg=()
if [[ "$TF_DRIFT" == true || "$EXTERNAL" == true ]]; then
  drift_arg=(--drift-detected)
fi
if [[ "$DECISION" == RequireApproval ]]; then
  iacstack progress "${drift_arg[@]}" --phase Waiting --reason ManualApproval
else
  iacstack progress "${drift_arg[@]}" --phase Running
fi

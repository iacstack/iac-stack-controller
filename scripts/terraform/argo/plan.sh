#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lib=$(cd "$(dirname "$0")/.." && pwd)
source "$lib/plan.sh"
iacstack resolve --reference "$revision" --binding "$binding"
: > /tmp/execution-state
: > /tmp/execution-result
echo "$token" > /tmp/plan-token
# Keep identical bytes in the Argo parameter and the file used for the review digest.
text=$(terraform show -no-color "$WORK_DIR/change.plan")
[[ -n "$text" && ${#text} -lt 12000 ]]
printf '%s' "$text" > "$WORK_DIR/review.txt"
if [[ "$status" == 0 && "$operation" == apply ]]; then
  echo none > /tmp/plan-action
  iacstack result --outcome NoChanges
else
  echo apply > /tmp/plan-action
  iacstack progress --phase Waiting --reason ManualApproval
fi

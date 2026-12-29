#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
case "$IAC_TOOL" in
  terraform|ansible) lib=$(cd "$(dirname "$0")/../../$IAC_TOOL" && pwd) ;;
  *) echo "Unknown review adapter" >&2; exit 1 ;;
esac
source "$lib/plan.sh"
iacstack execution binding --reference "$revision" --binding "$binding"
: > /tmp/execution-state
: > /tmp/execution-result
echo "$token" > /tmp/plan-token
# Keep identical bytes in the Argo parameter and the file used for the review digest.
text=$(review_text)
[[ -n "$text" && ${#text} -lt 12000 ]]
printf '%s' "$text" > "$WORK_DIR/review.txt"
if [[ "$status" == 0 && "$operation" == apply ]]; then
  echo none > /tmp/plan-action
  iacstack execution result --outcome NoChanges
else
  echo apply > /tmp/plan-action
  iacstack execution progress --phase Waiting --reason ManualApproval
fi

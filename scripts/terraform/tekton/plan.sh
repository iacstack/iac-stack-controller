#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
lib=$(cd "$(dirname "$0")/.." && pwd)
source "$lib/plan.sh"
decision=RequireApproval
if [[ "$status" == 0 && "$operation" == apply ]]; then
  decision=NoChanges
  token=none
else
  terraform show -no-color "$WORK_DIR/change.plan" > /review/plan
  [[ -s /review/plan && $(wc -c < /review/plan) -le 524288 ]]
  iacstack approval request --plan-id "$token" --artifact plan --ttl 1h --review-file /review/plan
  cp /tmp/iacstack-approval-request /review/approval
  jq -n --arg name "review-$WORKFLOW" --arg uid "$IACSTACK_WORKFLOW_UID" \
    --arg id "$token" --rawfile plan /review/plan \
    '{apiVersion:"v1",kind:"Secret",immutable:true,metadata:{name:$name,annotations:{
      "iacstack.io/run-uid":$uid,"iacstack.io/plan-id":$id}},data:{plan:($plan|@base64)}}' > /review/secret
fi
jq -cn --arg workflow "$WORKFLOW" --arg uid "$IACSTACK_WORKFLOW_UID" \
  --arg intentHash "$intent_hash" --arg reference "$revision" --arg binding "$binding" \
  --arg decision "$decision" '{workflow:$workflow,uid:$uid,intentHash:$intentHash,
    reference:$reference,binding:$binding,decision:$decision}' > /review/signal
printf %s "$decision" > /tekton/results/decision
printf %s "$token" > /tekton/results/plan-id

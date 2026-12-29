#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
if [[ -f /review/approval ]]; then
  digest=$(sha256sum /review/plan)
  jq -ce --arg digest "${digest%% *}" --slurpfile receipt /review/receipt \
    --slurpfile approval /review/approval \
    '. + {planID:$approval[0].planID,approval:$approval[0],secretUID:$receipt[0].metadata.uid,
      reviewDigest:$digest}' /review/signal > /tekton/results/signal
else
  cp /review/signal /tekton/results/signal
fi

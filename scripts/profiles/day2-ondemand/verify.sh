#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
jq -e --arg hash "$(jq -r '.intentHash' <<< "$INTENT")" \
  --arg id "$(jq -r '.intent.inputs.instance_id' <<< "$INTENT")" \
  --arg op "$(jq -r '.intent.inputs.operation' <<< "$INTENT")" \
  '.intent_hash == $hash and .instance_id == $id and .operation == $op' <<< "$ACTION_CONTEXT" >/dev/null
ID=$(jq -r '.instance_id' <<< "$ACTION_CONTEXT")
case "$ID" in local-a|local-b) ;; *) exit 1 ;; esac
TARGET=$(kubectl -n day2-targets get configmap "$ID" -o json)
jq -e --arg uid "$(jq -r '.target_uid' <<< "$ACTION_CONTEXT")" '.metadata.uid == $uid and
  .metadata.labels["iacstack.io/day2-enrolled"] == "true" and .data.agent == "installed"' <<< "$TARGET" >/dev/null
OUTCOME=NoChanges; if jq -e '.needs_change == true' <<< "$ACTION_CONTEXT" >/dev/null; then OUTCOME=Verified; fi
DIGEST=$(printf '%s' "$ACTION_CONTEXT" | sha256sum | cut -d' ' -f1)
iacstack result --outcome "$OUTCOME" --reason LocalAgentVerified --detail "actionDigest=$DIGEST"

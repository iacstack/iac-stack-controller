#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
ID=$(jq -r '.instance_id' <<< "$ACTION_CONTEXT")
case "$ID" in local-a|local-b) ;; *) exit 1 ;; esac
jq -e --arg hash "$(jq -r '.intentHash' <<< "$INTENT")" \
  --arg id "$(jq -r '.intent.inputs.instance_id' <<< "$INTENT")" \
  --arg op "$(jq -r '.intent.inputs.operation' <<< "$INTENT")" \
  '.intent_hash == $hash and .instance_id == $id and .operation == $op' <<< "$ACTION_CONTEXT" >/dev/null
jq -e '.needs_change == true and .operation == "install"' <<< "$ACTION_CONTEXT" >/dev/null
TARGET_UID=$(jq -r '.target_uid' <<< "$ACTION_CONTEXT")
RV=$(jq -r '.resource_version' <<< "$ACTION_CONTEXT")
TARGET=$(kubectl -n day2-targets get configmap "$ID" -o json)
jq -e --arg uid "$TARGET_UID" --arg rv "$RV" '.metadata.uid == $uid and .metadata.resourceVersion == $rv and
  .metadata.labels["iacstack.io/day2-enrolled"] == "true" and .data.agent == "absent"' <<< "$TARGET" >/dev/null
DIGEST=$(printf '%s' "$ACTION_CONTEXT" | sha256sum | cut -d' ' -f1)
# Claim first. An error or ambiguous response exits without mutation.
iacstack authorization claim --token "day2-$DIGEST" --timeout 60s
PATCH=$(jq -cn --arg uid "$TARGET_UID" --arg rv "$RV" '[
  {op:"test",path:"/metadata/uid",value:$uid},
  {op:"test",path:"/metadata/resourceVersion",value:$rv},
  {op:"replace",path:"/data/agent",value:"installed"}]')
kubectl -n day2-targets patch configmap "$ID" --type=json -p "$PATCH" >/dev/null

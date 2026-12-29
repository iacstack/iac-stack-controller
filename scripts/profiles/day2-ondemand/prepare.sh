#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
iacstack intent read > /tmp/request.json
# This local reference names the recipe; no Git checkout is claimed.
jq -e '.intent.operation == "apply" and .intent.deleting == false and
  .intent.sourceRef == {repository:"local-day2",path:"enrolled-configmaps",version:"local-day2-v1"} and
  (.intent.inputs | keys | sort) == ["instance_id","operation"]' /tmp/request.json >/dev/null
ID=$(jq -r '.intent.inputs.instance_id' /tmp/request.json)
OP=$(jq -r '.intent.inputs.operation' /tmp/request.json)
case "$ID" in local-a|local-b) ;; *) exit 1 ;; esac
case "$OP" in install|verify) ;; *) exit 1 ;; esac
TARGET=$(kubectl -n day2-targets get configmap "$ID" -o json)
jq -e --arg id "$ID" '.kind == "ConfigMap" and .metadata.namespace == "day2-targets" and
  .metadata.name == $id and .metadata.labels["iacstack.io/day2-enrolled"] == "true" and
  (.data.agent == "absent" or .data.agent == "installed")' <<< "$TARGET" >/dev/null
AGENT=$(jq -r '.data.agent' <<< "$TARGET")
test "$OP" != verify || test "$AGENT" = installed
CHANGE=false; if [ "$OP" = install ] && [ "$AGENT" = absent ]; then CHANGE=true; fi
jq -cnS --arg id "$ID" --arg op "$OP" --argjson change "$CHANGE" \
  --arg uid "$(jq -r '.metadata.uid' <<< "$TARGET")" \
  --arg rv "$(jq -r '.metadata.resourceVersion' <<< "$TARGET")" \
  --arg hash "$(jq -r '.intentHash' /tmp/request.json)" \
  '{instance_id:$id,operation:$op,target_uid:$uid,resource_version:$rv,intent_hash:$hash,needs_change:$change}' > /tmp/action-context
printf '%s' "$CHANGE" > /tmp/needs-change
iacstack resolve --reference local-day2-v1 --binding day2-targets-enrolled-v1

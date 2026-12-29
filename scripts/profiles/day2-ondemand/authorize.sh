#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
jq -e --arg hash "$(jq -r '.intentHash' <<< "$INTENT")" \
  --arg id "$(jq -r '.intent.inputs.instance_id' <<< "$INTENT")" \
  --arg op "$(jq -r '.intent.inputs.operation' <<< "$INTENT")" \
  '.intent_hash == $hash and .instance_id == $id and .operation == $op' <<< "$ACTION_CONTEXT" >/dev/null
DIGEST=$(printf '%s' "$ACTION_CONTEXT" | sha256sum | cut -d' ' -f1)
iacstack authorization request --token "day2-$DIGEST"

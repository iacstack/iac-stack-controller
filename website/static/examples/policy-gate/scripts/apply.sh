#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
# Apply the saved plan only, after approval/routing and the technical handshake.
[[ $(plan_id) == "$1" ]]
iacstack authorization claim --token "$1" --timeout 2m
cd /workspace/module
"$IAC_ENGINE" apply -input=false /workspace/change.plan > /workspace/apply.log 2>&1

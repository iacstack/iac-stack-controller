#!/usr/bin/env bash
set -euo pipefail
# An empty/malformed report or unknown action is an error, never an Allow.
jq -er '.deployment_decision.action | select(.=="Allow" or .=="RequireApproval" or .=="Deny")' "$1"

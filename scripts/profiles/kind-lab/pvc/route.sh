#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
: > /tmp/authorization-request
: > /tmp/execution-result
: > /tmp/execution-state
case "$DECISION" in
  NoChanges) iacstack result --outcome NoChanges ;;
  Deny) iacstack result --outcome Blocked --reason PolicyDenied ;;
  RequireApproval) iacstack progress --phase Waiting --reason ManualApproval ;;
  AutoApply) iacstack authorization request --token "$TOKEN" ;;
  *) exit 1 ;;
esac

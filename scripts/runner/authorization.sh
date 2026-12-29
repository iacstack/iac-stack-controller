#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
umask 077
: > /tmp/authorization-request
: > /tmp/execution-result
if [[ "$APPROVAL" == Approve ]]; then
  iacstack authorization request --token "$TOKEN"
else
  iacstack result --outcome Blocked --reason ApprovalRejected
fi

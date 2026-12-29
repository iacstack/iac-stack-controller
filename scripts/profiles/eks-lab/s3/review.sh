#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
[[ "$(sha256sum /tmp/plan.txt | cut -d ' ' -f1)" == "$EXPECTED_DIGEST" ]]
iacstack approval request --plan-id "$TOKEN" --artifact plan-review-text --ttl 1h --review-file /tmp/plan.txt

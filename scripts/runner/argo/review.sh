#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
iacstack approval request --plan-id "$TOKEN" --artifact plan-review-text --ttl 1h --review-file "$WORK_DIR/review.txt"

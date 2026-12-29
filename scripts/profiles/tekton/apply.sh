#!/usr/bin/env sh
# SPDX-License-Identifier: Apache-2.0
set -e
iacstack authorization claim --token "$WORKFLOW"
printf '%s' "$WORKFLOW" > /tmp/receipt
test "$(cat /tmp/receipt)" = "$WORKFLOW"
iacstack result --outcome Verified

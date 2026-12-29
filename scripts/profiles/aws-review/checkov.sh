#!/usr/bin/env sh
# SPDX-License-Identifier: Apache-2.0
set -eu
checkov -f /tmp/plan.json --framework terraform_plan --soft-fail -o json > /tmp/checkov.json
jq -er '.results.failed_checks | length' /tmp/checkov.json > /tmp/findings
jq -r --arg check "$BLOCK_CHECK"             '$check != "" and any(.results.failed_checks[]; .check_id == $check)'             /tmp/checkov.json > /tmp/security-blocked

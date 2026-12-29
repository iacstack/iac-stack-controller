#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
source "$lib/context.sh"
source "$lib/../runner/checkout.sh"
run_ansible prepare
run_ansible syntax
check_project check
status=0
if jq -e '.changed' /tmp/check.json >/dev/null; then status=2; fi
review_text() {
  jq -S . /tmp/check.json
}

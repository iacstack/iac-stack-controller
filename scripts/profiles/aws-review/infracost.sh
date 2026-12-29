#!/usr/bin/env sh
# SPDX-License-Identifier: Apache-2.0
set -eu
infracost scan /tmp/plan.json --json > /tmp/infracost.json
test -s /tmp/infracost.json
infracost inspect --file /tmp/infracost.json --summary > /tmp/cost-summary.txt
test -s /tmp/cost-summary.txt

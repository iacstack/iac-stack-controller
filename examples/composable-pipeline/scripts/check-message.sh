#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Optional check in the composable pipeline tutorial.
set -euo pipefail
message="$(iacstack intent get inputs.message)"
[[ ${#message} -le 80 ]]

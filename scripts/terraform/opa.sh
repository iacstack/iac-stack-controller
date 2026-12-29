#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Optional gate. The calling step supplies a policy, an input file and a boolean rule.
set -eu
test "$#" -eq 3
exec opa eval --fail --strict-builtin-errors --format=raw \
  --data "$1" --input "$2" "$3 == true"

#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tool=$1
adapter=$2
python3 /usr/share/iacstack/runtime.py prepare "$tool" /tmp/toolchain
python3 /usr/share/iacstack/runtime.py verify "$tool" /tmp/toolchain
export PATH="/tmp/toolchain/payload/bin:$PATH"

if [[ $# == 2 ]]; then
  exec bash "$adapter"
fi

# Composition extension only. Preserve the adapter's own $0 for relative imports.
shift 3
BASH_ARGV0=$adapter
[[ $0 == "$adapter" ]]
source "$adapter"
if [[ "$operation" == apply ]] && jq -e '.intent.outputs | length > 0' <<< "$intent" >/dev/null; then
  if [[ "$adapter" == */plan.sh ]]; then
    [[ "$status" == 0 ]] || exit 0
    outcome=NoChanges
  else
    outcome=Verified
  fi
  terraform output -json | iacstack execution result --outcome "$outcome" --collect-outputs
fi

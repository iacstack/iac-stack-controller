#!/usr/bin/env bash
# Applies the exact saved plan authorized for this run and verifies the result.

set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"
source "$script_dir/helpers/auth.sh"

# Get fresh credentials and verify the reviewed plan still matches this run.
authenticate
cd "$work_module_dir"
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
[[ "$(plan_token)" == "$TOKEN" ]]
# Claim permission to apply, if required, before changing anything.
if [[ "$AUTHORIZATION_ENABLED" == true ]]; then
  iacstack authorization claim --token "$TOKEN" --timeout 30s
fi
"$IAC_ENGINE" apply -input=false "$plan"
# Verify the result: a second plan must find no remaining changes.
"$IAC_ENGINE" plan -input=false -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified

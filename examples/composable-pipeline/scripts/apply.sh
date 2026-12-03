#!/usr/bin/env bash
set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/runtime.sh"
source "$script_dir/auth.sh"

authenticate
cd "$source_dir/$module"
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
[[ "$(plan_token)" == "$TOKEN" ]]
if [[ "$AUTHORIZATION_ENABLED" == true ]]; then
  iacstack authorization claim --token "$TOKEN" --timeout 30s
fi
"$IAC_ENGINE" apply -input=false "$plan"
"$IAC_ENGINE" plan -input=false -detailed-exitcode "${plan_args[@]}"
iacstack result --outcome Verified

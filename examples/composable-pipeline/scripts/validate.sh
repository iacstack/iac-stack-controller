#!/usr/bin/env bash
# Checks out the pinned module and validates its Terraform/OpenTofu configuration.

set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/helpers/execution-context.sh"

# Check out the exact commit approved for this run.
git init -q "$source_dir"
git -C "$source_dir" fetch -q --depth=1 "$repository" "$reference"
git -C "$source_dir" checkout -q --detach FETCH_HEAD
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
prepare_module
cd "$work_module_dir"
# Check formatting and configuration without opening the remote state.
"$IAC_ENGINE" fmt -check -recursive
"$IAC_ENGINE" init -backend=false -input=false
"$IAC_ENGINE" validate

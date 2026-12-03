#!/usr/bin/env bash
set -euo pipefail
umask 077
script_dir="$(dirname -- "${BASH_SOURCE[0]}")"
source "$script_dir/runtime.sh"

git init -q "$source_dir"
git -C "$source_dir" fetch -q --depth=1 "$repository" "$reference"
git -C "$source_dir" checkout -q --detach FETCH_HEAD
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$reference" ]]
cd "$source_dir/$module"
"$IAC_ENGINE" fmt -check -recursive
"$IAC_ENGINE" init -backend=false -input=false
"$IAC_ENGINE" validate

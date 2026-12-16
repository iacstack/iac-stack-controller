#!/usr/bin/env bash
# Fetch the pinned amd64 release and its bundled notices into an empty directory.
set -euo pipefail
dir=${1:?expected an empty output directory}
[[ -d "$dir" && -z $(find "$dir" -mindepth 1 -maxdepth 1 -print -quit) ]]
version=v1.0.0
sha256=fe6549abdc97996eeeb5407dbeaad704f61c9d76e0199089249f1484316d30ef
archive="iac-policy-gate_${version}_linux_amd64.tar.gz"
download="$dir/$archive"
trap 'rm -f -- "$download"' EXIT
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 3 --max-time 120 \
  "https://github.com/iacstack/iac-policy-gate/releases/download/$version/$archive?run=${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}" -o "$download"
printf '%s  %s\n' "$sha256" "$download" | sha256sum --check
tar -xzf "$download" -C "$dir" iac-policy-gate third-party
chmod 0755 "$dir/iac-policy-gate"
[[ $("$dir/iac-policy-gate" --version) == "$version" && -d "$dir/third-party" ]]

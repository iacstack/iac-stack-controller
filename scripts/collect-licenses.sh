#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Preserve upstream legal files at their original module-relative paths.
set -euo pipefail
destination=${1:?Supply a fresh legal-directory path}; shift
[[ $# -gt 0 ]] || { echo 'Supply the actual Go main packages.' >&2; exit 1; }
[[ ! -e "$destination" ]] || { echo 'Refusing to overwrite an existing legal directory.' >&2; exit 1; }
mkdir -p "$destination"
cp LICENSE NOTICE THIRD_PARTY_NOTICES.md "$destination/"
cp -R LICENSES "$destination/"
mkdir -p "$destination/third-party/go"
cp "$(go env GOROOT)/LICENSE" "$destination/third-party/go/LICENSE"
if [[ -f "$(go env GOROOT)/PATENTS" ]]; then cp "$(go env GOROOT)/PATENTS" "$destination/third-party/go/PATENTS"; fi
go version > "$destination/toolchain.txt"
modules=$(mktemp)
trap 'rm -f -- "$modules"' EXIT
go list -buildvcs=false -mod=readonly -deps -f '{{with .Module}}{{if not .Main}}{{.Path}}{{"\t"}}{{.Version}}{{"\t"}}{{.Dir}}{{end}}{{end}}' "$@" | sort -u > "$modules"
while IFS=$'\t' read -r module version directory; do
  [[ -n "$module" ]] || continue
  target="$destination/third-party/$module"
  mkdir -p "$target"
  found=false
  while IFS= read -r -d '' file; do
    relative=${file#"$directory/"}
    mkdir -p "$target/$(dirname "$relative")"
    cp -- "$file" "$target/$relative"
    found=true
  done < <(find "$directory" -type f \( -iname 'LICENSE*' -o -iname 'LICENCE*' -o -iname 'COPYING*' -o -iname 'COPYRIGHT*' -o -iname 'NOTICE*' -o -iname 'PATENTS*' -o -iname 'AUTHORS*' \) -print0 | sort -z)
  $found || { printf 'No legal files found for %s\n' "$module" >&2; exit 1; }
  printf '%s\t%s\n' "$module" "$version" >> "$destination/go-modules.tsv"
done < "$modules"
printf 'Preserved own notices, Go notices and nested legal files for %s linked modules.\n' "$(wc -l < "$destination/go-modules.tsv")"

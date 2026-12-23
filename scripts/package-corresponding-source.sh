#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail
destination=${1:?Supply an output directory}
release_version=${2:-dev}
mkdir -p "$destination"
destination=$(cd "$destination" && pwd)
root=$(git rev-parse --show-toplevel)
cd "$root"
python3 scripts/check-source-inputs.py
revision=$(git rev-parse HEAD)
name=$(basename "$(go list -m)")
archive="$destination/${name}_${revision}_source.tar.gz"
[[ ! -e "$archive" ]] || { echo 'Refusing to overwrite a source archive.' >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/source"
git archive HEAD | tar -x -C "$work/source"
cd "$work/source"
before=$(sha256sum go.mod go.sum)
# Vendoring supplies the exact linked Go source, not just dependency URLs.
go mod vendor
[[ $(sha256sum go.mod go.sum) == "$before" ]]
case "$name" in
  iac-stack-controller) targets=(./cmd ./cmd/iacstack);;
  iac-policy-gate) targets=(./cmd/iac-policy-gate);;
  *) echo 'Unknown project main packages.' >&2; exit 1;;
esac
bash scripts/collect-licenses.sh _corresponding-source-legal "${targets[@]}"
# Full upstream module archives retain non-Go preferred sources as well (for
# example OPA's embedded/compiled subcomponents), alongside the offline vendor.
mkdir corresponding-source-dependencies
while IFS=$'\t' read -r module module_version; do
  escaped=$(printf '%s' "$module" | sed -E 's/([A-Z])/!\L\1/g')
  source_zip="$(go env GOMODCACHE)/cache/download/$escaped/@v/$module_version.zip"
  [[ -s "$source_zip" ]] || { printf 'Missing complete upstream source: %s@%s\n' "$module" "$module_version" >&2; exit 1; }
  target="corresponding-source-dependencies/$module@$module_version.zip"
  mkdir -p "$(dirname "$target")"
  cp "$source_zip" "$target"
  sha256sum "$target" >> corresponding-source-dependencies/SHA256SUMS
done < _corresponding-source-legal/go-modules.tsv
printf '%s\n' "$revision" > SOURCE_REVISION
printf '%s\n' "$release_version" > SOURCE_VERSION
go version > SOURCE_TOOLCHAIN
cat > SOURCE_BUILD_NOTES <<'NOTES'
Use the Go version in SOURCE_TOOLCHAIN. From this source directory:
Controller: CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags='-s -w' -o manager ./cmd
Controller CLI: CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags='-s -w' -o iacstack ./cmd/iacstack
Policy Gate (amd64 or arm64): VERSION=$(cat SOURCE_VERSION); CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags="-X main.version=$VERSION" -o iac-policy-gate ./cmd/iac-policy-gate
Run the commands for this project only; see go.mod for its name. The repository includes build/install scripts. Full upstream module archives accompany the offline vendor directory. Preserve individual third-party notices; see THIRD_PARTY_NOTICES.md and _corresponding-source-legal/. Unmodified general-purpose tools and system libraries are not vendored here. Website/base-image source and distribution review remains artifact-specific. Separate Terraform/OpenTofu executable sources and complete OS/base-image sources are not included by this packager; see licensing/engine-distribution.md and review those components for the final artifact.
NOTES
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -czf "$archive" source
printf '%s\n' "$archive"

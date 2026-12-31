#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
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
# Preserve historical indexes and select native source closure by exact release.
# Original archives remain opaque; every copy is checked against public pins.
if [[ "$name" == iac-stack-controller && -f licensing/upstream-source-index.json ]]; then
  upstream_args=(--index licensing/upstream-source-index.json --output corresponding-source-upstream)
  if [[ -n "${IACSTACK_UPSTREAM_SOURCE_CACHE:-}" ]]; then
    upstream_args+=(--cache "$IACSTACK_UPSTREAM_SOURCE_CACHE")
  fi
  metadata_args=()
  case "${IACSTACK_SOURCE_OFFLINE:-0}" in
    0) upstream_args+=(--fetch);;
    1) metadata_args+=(--offline);;
    *) echo 'IACSTACK_SOURCE_OFFLINE must be 0 or 1.' >&2; exit 1;;
  esac
  profile=legacy
  if [[ "$release_version" != dev ]]; then
    profile=$(python3 -B scripts/release_profile.py "$release_version")
  fi
  if [[ "$profile" == native ]]; then
    python3 -B scripts/collect-native-runner-sources.py --include-system "${upstream_args[@]:2}"
  else
    python3 scripts/collect-upstream-sources.py "${upstream_args[@]}"
  fi
  python3 scripts/package-go-module-metadata.py collect --source "$PWD" \
    --output "$PWD/corresponding-source-module-metadata" "${metadata_args[@]}"
fi
printf '%s\n' "$revision" > SOURCE_REVISION
printf '%s\n' "$release_version" > SOURCE_VERSION
go version > SOURCE_TOOLCHAIN
cat > SOURCE_BUILD_NOTES <<'NOTES'
Use the Go version in SOURCE_TOOLCHAIN. From this source directory:
Controller: CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags='-s -w' -o manager ./cmd
Controller CLI: CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags='-s -w' -o iacstack ./cmd/iacstack
Policy Gate (amd64 or arm64): VERSION=$(cat SOURCE_VERSION); CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -mod=vendor -trimpath -ldflags="-X main.version=$VERSION" -o iac-policy-gate ./cmd/iac-policy-gate
Run the commands for this project only; see go.mod for its name. The repository includes build/install scripts. Full upstream module archives accompany the offline vendor directory. Preserve individual third-party notices; see THIRD_PARTY_NOTICES.md and _corresponding-source-legal/. Unmodified general-purpose tools and system libraries are not vendored here. Website/base-image source and distribution review remains artifact-specific. For Controller archives with licensing/upstream-source-index.json, corresponding-source-upstream/ contains verified original Terraform/OpenTofu sources, their module archives and the indexed Debian source descriptors/originals/patches. SOURCEINDEX.json identifies exact versions, public origins and hashes; retain each original's terms. For v0.9.0 the native collection also includes Kubernetes v1.36.8 (including vendor and staging), the six pinned module overlays and Go 1.26.12 sources for the patched kubectl build in scripts/build-kubectl.sh. See licensing/native/kubectl.json and kubectl-NOTICES.txt. For v0.8.6, SOURCEINDEX.json covers all four images on Linux amd64 and arm64, including Python, pip and the Ansible dependency sources. Earlier indexes cover three Linux amd64 images. It does not include optional Day2/Policy Gate extensions or claim all toolchain sources, future artifact applicability, legal approval or public availability. See licensing/upstream-source-delivery.md for source access and inventory updates.
NOTES
if [[ -d corresponding-source-module-metadata ]]; then
  cat >> SOURCE_BUILD_NOTES <<'READONLY'

The vendor commands above are functional offline builds. They can differ in
embedded Go build information from the official -mod=readonly binaries.
For the matching readonly module profile, first create a NEW file proxy:
  python3 scripts/package-go-module-metadata.py stage-proxy --source "$PWD" --output /absolute/fresh/proxy
Then use a fresh GOMODCACHE/GOCACHE, GOPROXY=file:///absolute/fresh/proxy,
GOSUMDB=off, GOTOOLCHAIN=local, GOWORK=off and the exact SOURCE_TOOLCHAIN.
Run the Controller/CLI commands above with -mod=readonly instead of -mod=vendor.
The root go.mod/go.sum and authentic linked-module metadata are preserved;
this is a reproducible-build profile, not a claim that every host/toolchain or
source archive from an earlier candidate gives byte-identical binaries.
READONLY
fi
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -czf "$archive" source
printf '%s\n' "$archive"

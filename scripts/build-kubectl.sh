#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build only cmd/kubectl. Inputs are the verified upstream archive and modules
# already authenticated by the Controller go.sum. No online module resolution.
set -euo pipefail
[[ $(go env GOVERSION) == go1.26.12 && ( $1 == amd64 || $1 == arm64 ) ]]
cpu=$1
output=$(realpath -m "$2")
archive=$3
echo "82fb67ec4ecba138357b456ac8ba0c3f5720dc50d3367a4a3a6c5a8a4ceb353a  $archive" | sha256sum -c -
go mod verify
cache=$(go env GOMODCACHE)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar -xzf "$archive" -C "$work"
cd "$work/kubernetes-1.36.8"
# Replace whole module trees, including the transitive x/net imports linked
# by kubectl. Only this executable is built from the temporary workspace.
while read -r module version sha; do
  echo "$sha  $cache/cache/download/$module/@v/$version.zip" | sha256sum -c -
  dest=vendor/$module
  if [[ -d $dest ]]; then mv "$dest" "$work/$(basename "$dest").old"; fi
  cp -R "$cache/$module@$version" "$dest"
  chmod -R u+w "$dest"
  sed -i -E "s|^(# $module )v[^ ]+$|\\1$version|" vendor/modules.txt
  sed -i -E "s|^(\\s+$module )v[^ ]+|\\1$version|" go.mod staging/src/k8s.io/*/go.mod
  grep -Fxq "# $module $version" vendor/modules.txt
done <<'MODULES'
golang.org/x/net v0.64.0 d6118fb0b4e314f520d73c7e3eed71f5442cdeeb49e6ef141b8826f95d5080d7
golang.org/x/text v0.44.0 e51c60a7d121a493048b1638023983ce183bd5d70df1db495423ce1415663202
golang.org/x/sys v0.50.0 b115e8a144a7c9d1df3ffb8af20b283e162844b5b624a97ee342955cca69b9e6
golang.org/x/term v0.48.0 3f6dfe1b6031005d556ad54027c191636299aa4496fd631d1b1dcd23ada8bec7
go.opentelemetry.io/otel v1.47.0 275ce19c11b3f26830a4b3d884e6a59f3e4ef51e519ef3fc3bcbcc5e71f9b37d
go.opentelemetry.io/otel/trace v1.47.0 dfffa6cb848954b5d3413007b6553ad3e508a9fc992a81ab4bd9026c236229be
MODULES
sed -i '/^go.opentelemetry.io\/otel\/semconv\/v1.39.0$/a go.opentelemetry.io/otel/semconv/v1.43.0' vendor/modules.txt
version=k8s.io/component-base/version
flags="-s -w -buildid= -X $version.gitMajor=1 -X $version.gitMinor=36 -X $version.gitVersion=v1.36.8+iacstack.1 -X $version.gitCommit=1abd67dc4ffb0df7ceec088d2235ed34f0e2f398 -X $version.gitTreeState=dirty"
CGO_ENABLED=0 GOOS=linux GOARCH="$cpu" go build -mod=vendor -trimpath -buildvcs=false -ldflags="$flags" -o "$output" ./cmd/kubectl

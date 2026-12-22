#!/usr/bin/env bash
# Build locally. Nothing is pushed to a registry by this script.
set -euo pipefail
engine=${1:?Usage: build-runner.sh terraform|opentofu IMAGE [SOURCE_REVISION]}
image=${2:?Supply your runner image name}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
revision=${3:-$(git -C "$here" rev-parse HEAD)}
[[ "$revision" =~ ^[a-f0-9]{40}$ ]]
case "$engine" in
  terraform) executable=terraform; base=ghcr.io/iacstack/iacstack-runner-terraform@sha256:611730881bb171ec4634b1ad8c2a34891e07e436f528dc56d32d88bbf6c9f9de;;
  opentofu) executable=tofu; base=ghcr.io/iacstack/iacstack-runner-opentofu@sha256:4bf4b9bb0d8cb69f29cc649a5f7c336683c6289e99ce80e13bb993274b646e8a;;
  *) echo 'Choose terraform or opentofu' >&2; exit 2;;
esac
context=$(mktemp -d /tmp/iacstack-policy-build.XXXXXXXX)
cleanup() { [[ "$context" == /tmp/iacstack-policy-build.* ]] && rm -rf -- "$context"; }
trap cleanup EXIT
cp "$here/Dockerfile" "$context/"
cp -R "$here/scripts" "$here/module" "$here/policies" "$context/"
release=https://github.com/iacstack/iac-policy-gate/releases/download/v1.1.0
curl -fsSL --retry 3 "$release/iac-policy-gate_v1.1.0_linux_amd64.tar.gz" -o "$context/gate.tar.gz"
printf '2e99ba5138802fd2121e3351c2eb8392cb960ea08d6c5a22691873df3533e5ce  %s\n' "$context/gate.tar.gz" | sha256sum -c -
tar -xzf "$context/gate.tar.gz" -C "$context" iac-policy-gate
curl -fsSL --retry 3 https://raw.githubusercontent.com/iacstack/iac-policy-gate/08850bd29f99559e9c30b859d5949fee2582eebb/LICENSE -o "$context/gate.LICENSE"
docker build --build-arg "RUNNER_BASE=$base" --build-arg "ENGINE=$executable" \
  --build-arg "SOURCE_REVISION=$revision" --label "org.opencontainers.image.revision=$revision" \
  -t "$image" "$context"
printf 'Built %s for %s from example revision %s\n' "$image" "$engine" "$revision"

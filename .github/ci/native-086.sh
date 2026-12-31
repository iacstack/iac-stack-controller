#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Private, disposable PR verification. Never push or export unapproved payloads.
set -euo pipefail
case "$(uname -m):$ARCH:$RUNNER_ARCH" in
  x86_64:amd64:X64|aarch64:arm64:ARM64) ;;
  *) echo 'Native architecture mismatch' >&2; exit 1 ;;
esac
if [[ "${1:-build}" == build ]]; then
  docker buildx create --use
fi
record_inventory() {
  python3 -B scripts/native-image-inventory.py "$target" "$config" "$@"
  if [[ "$mode" == accept ]]; then
    cmp "$RUNNER_TEMP/$target-inventory.json" "$BUNDLE/native/$ARCH/$target-inventory.json"
  fi
}
# Only copy single, regular smoke inputs. Keep the download area and evidence private.
smoke_input() {
  [[ -f "$1" && ! -L "$1" && $(stat -c %h -- "$1") == 1 ]] || return 1
  install -m 0444 -- "$1" "$2"
}
mode=${1:-build}
for target in controller runner-terraform runner-opentofu runner-ansible; do
  layout="$RUNNER_TEMP/$target"
  image="iacstack-$target:$VERSION"
  if [[ "${1:-build}" == build ]]; then
  docker buildx build --pull --platform "linux/$ARCH" --target "$target" --tag "ghcr.io/iacstack/$image" \
    --label "org.opencontainers.image.revision=$GITHUB_SHA" \
    --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
    --label "org.opencontainers.image.version=$VERSION" \
    --provenance=mode=min --sbom=true --output "type=oci,dest=$layout,tar=false" .
  else
    layout="$BUNDLE/$target"
  fi
  config=$(python3 -B .github/ci/native-oci.py "$layout" "$ARCH")
  if [[ "${1:-build}" == build ]]; then
    skopeo copy "oci:$layout" "docker-daemon:$image"
  fi
  test "$(docker image inspect --format '{{.Id}}' "$image")" = "$config"
  test "$(docker image inspect --format '{{.Architecture}}' "$image")" = "$ARCH"
  test "$(docker image inspect --format '{{.Config.User}}' "$image")" = 10001:10001
  docker image inspect --format '{{.Size}}' "$image"
  if [[ "$target" == controller ]]; then
    docker run --rm --network none --read-only "$image" --help
    record_inventory
    continue
  fi
  # Stage pinned inputs separately. The smoke and all executions stay offline.
  cache=$(mktemp -d "$RUNNER_TEMP/runtime.XXXXXXXX")
  smoke="$cache/smoke"
  mkdir -m 0700 "$cache/mirror" "$smoke"
  smoke_input "$PWD/tests/release/runner_086.sh" "$smoke/smoke.sh"
  smoke_input "$PWD/tests/release/runtime_smoke.sh" "$smoke/runtime-smoke.sh"
  mounts=()
  evidence=()
  if [[ "$target" == runner-ansible ]]; then
    docker run --rm --read-only --tmpfs /tmp:rw,mode=1777 --user "$(id -u):$(id -g)" \
      -v "$cache/mirror:/mirror" --entrypoint python "$image" -I -m pip --isolated \
      --disable-pip-version-check download --no-cache-dir --only-binary=:all: --require-hashes \
      -r /usr/share/iacstack/ansible.lock --dest /mirror
    # pip --find-links enumerates this directory. Export only the locked wheels.
    mkdir -m 0755 "$smoke/mirror"
    for wheel in "$cache"/mirror/*.whl; do
      smoke_input "$wheel" "$smoke/mirror/"
    done
    smoke_input "$PWD/tests/release/ansible_inventory.py" "$smoke/verify.py"
    smoke_input "$PWD/licensing/native/python.json" "$smoke/inventory.json"
    mounts=(-v "$smoke/verify.py:/verify.py:ro" -v "$smoke/inventory.json:/inventory.json:ro")
  else
    engine=${target#runner-}
    case "$engine" in
      terraform) tool=terraform version=1.17.3 base=https://releases.hashicorp.com/terraform/1.17.3 ;;
      opentofu) tool=tofu version=1.13.13 base=https://github.com/opentofu/opentofu/releases/download/v1.13.13 ;;
      *) exit 1 ;;
    esac
    archive="${tool}_${version}_linux_${ARCH}.zip"
    curl --proto '=https' --proto-redir '=https' --retry 3 -fsSL "$base/$archive" -o "$cache/mirror/$archive"
    jq -er --arg t "$tool" --arg v "$version" --arg arch "$ARCH" '.[$t][$v][$arch]' \
      scripts/reference/archives.json | awk -v file="$cache/mirror/$archive" '{print $1 "  " file}' | sha256sum -c -
    jq -er --arg engine "$engine" --arg platform "linux/$ARCH" '
      [.engines[] | select(.engine == $engine and .verifiedPlatform == $platform)] |
      if length != 1 then error("Expected one native engine") else .[0] end |
      "\(.binarySHA256)  /tmp/attempt/payload/bin/" + (if $engine == "terraform" then "terraform" else "tofu" end) +
      "\n\(.noticeBundleSHA256)  /usr/share/licenses/iacstack/engines/\($engine)-NOTICES.txt"
    ' licensing/native/observed-images.json > "$cache/expected"
    # The runtime opens one known filename. It only needs traversal on the mirror.
    mkdir -m 0711 "$smoke/mirror"
    smoke_input "$cache/mirror/$archive" "$smoke/mirror/"
    smoke_input "$cache/expected" "$smoke/expected"
    mounts=(-v "$smoke/expected:/expected:ro")
    evidence=("$cache/observed")
  fi
  docker run --rm --network none --read-only --tmpfs /tmp:rw,exec,mode=1777 \
    -e IACSTACK_OFFLINE_MIRROR=/mirror -v "$smoke/mirror:/mirror:ro" "${mounts[@]}" \
    -v "$smoke/smoke.sh:/smoke.sh:ro" \
    -v "$smoke/runtime-smoke.sh:/runtime-smoke.sh:ro" "$image" /runtime-smoke.sh "$target" | tee "$cache/smoke.log"
  if [[ "$target" != runner-ansible ]]; then
    grep -E '^[a-f0-9]{64}  /tmp/attempt/payload/bin/(terraform|tofu)$' "$cache/smoke.log" > "$cache/observed"
  fi
  record_inventory "${evidence[@]}"
done

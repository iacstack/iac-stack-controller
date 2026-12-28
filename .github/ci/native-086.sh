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
for target in controller runner-terraform runner-opentofu runner-ansible; do
  layout="$RUNNER_TEMP/$target"
  image="iacstack-$target:v0.8.6"
  if [[ "${1:-build}" == build ]]; then
  docker buildx build --pull --platform "linux/$ARCH" --target "$target" --tag "ghcr.io/iacstack/$image" \
    --label "org.opencontainers.image.revision=$GITHUB_SHA" \
    --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
    --label "org.opencontainers.image.version=v0.8.6" \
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
  python3 -B scripts/native-image-inventory.py "$target" "$config"
  if [[ "${1:-build}" == accept ]]; then
    cmp "$RUNNER_TEMP/$target-inventory.json" "$BUNDLE/native/$ARCH/$target-inventory.json"
  fi
  if [[ "$target" == controller ]]; then
    docker run --rm --network none --read-only "$image" --help
    continue
  fi
  docker run --rm --network none --read-only --tmpfs /tmp:rw,exec,mode=1777 \
    -v "$PWD/tests/release/runner_086.sh:/smoke.sh:ro" "$image" -euc '
      test "$(id -u)" = 10001
      test -w "$HOME"
      test -s /etc/ssl/certs/ca-certificates.crt
      iacstack --help
      git --version
      jq --version
      case "$1" in
        runner-opentofu) ! command -v terraform || exit 1 ;;
        runner-terraform) ! command -v tofu || exit 1 ;;
      esac
      bash /smoke.sh "$1"
    ' bash "$target"
  if [[ "$target" == runner-ansible ]]; then
    docker run --rm --network none --read-only --entrypoint python \
      -v "$PWD/tests/release/ansible_inventory.py:/verify.py:ro" \
      -v "$PWD/licensing/native/python.json:/inventory.json:ro" "$image" /verify.py /inventory.json
  else
    engine=${target#runner-}
    jq -er --arg engine "$engine" --arg platform "linux/$ARCH" '
      .engines[] | select(.engine == $engine and .verifiedPlatform == $platform) |
      "\(.binarySHA256)  /usr/local/bin/" + (if $engine == "terraform" then "terraform" else "tofu" end) +
      "\n\(.noticeBundleSHA256)  /usr/share/licenses/iacstack/engines/\($engine)-NOTICES.txt"
    ' licensing/native/observed-images.json | docker run --rm --network none --read-only -i "$image" -c 'sha256sum -c -'
  fi
done

#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
case "$(uname -m):$ARCH:$RUNNER_ARCH" in
  x86_64:amd64:X64|aarch64:arm64:ARM64) ;;
  *) exit 1 ;;
esac
case "$TARGET" in
  runner-ansible|runner-terraform|runner-opentofu) ;;
  *) exit 1 ;;
esac
tag=runner-v0.1.0
layout="$RUNNER_TEMP/$TARGET"
image="iacstack-$TARGET:$tag"
docker buildx create --use
docker buildx build --pull --platform "linux/$ARCH" --target "$TARGET" --tag "ghcr.io/iacstack/$image" \
  --label "org.opencontainers.image.revision=$GITHUB_SHA" \
  --label "org.opencontainers.image.source=$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" \
  --label "org.opencontainers.image.version=$tag" \
  --provenance=mode=min --sbom=true --output "type=oci,dest=$layout,tar=false" .
config=$(python3 -B tests/runners/verify.py "$TARGET" "$ARCH" config)
skopeo copy "oci:$layout" "docker-daemon:$image"
test "$(docker image inspect --format '{{.Id}}' "$image")" = "$config"
test "$(docker image inspect --format '{{.Config.User}}' "$image")" = 10001:10001
python3 -B tests/runners/verify.py "$TARGET" "$ARCH" inventory
echo 'loaded=true' >> "$GITHUB_OUTPUT"
run=(docker run --pull never --rm --network none --read-only --cap-drop ALL
     --security-opt no-new-privileges --tmpfs /tmp:rw,exec,mode=1777)
"${run[@]}" -v "$PWD/tests/release/runner_086.sh:/smoke.sh:ro" "$config" -euc '
  test "$(id -u)" = 10001
  iacstack --help >/dev/null
  git --version
  jq --version
  bash /smoke.sh "$1"
' bash "$TARGET"
case "$TARGET" in
  runner-ansible)
    "${run[@]}" --entrypoint python -v "$PWD/tests/release/ansible_inventory.py:/verify.py:ro" \
      -v "$PWD/licensing/native/python.json:/inventory.json:ro" "$config" /verify.py /inventory.json
    "${run[@]}" -v "$PWD/tests/runners/runtime.sh:/runtime.sh:ro" "$config" /runtime.sh
    reference="$PWD/reference-data/references/workflows/ansible/argo"
    "${run[@]}" -v "$reference:/data:ro" "$config" -euc '
      iacstack contract validate /data/workflow.yaml --profile /data/contract-profile.json
      iacstack contract test /data/workflow.yaml --profile /data/contract-profile.json
    '
    ;;
  runner-terraform|runner-opentofu)
    case "$TARGET" in
      runner-terraform) file=terraform-nginx/workflow.yaml ;;
      runner-opentofu) file=kind-lab/quickstart-manual.yaml ;;
    esac
    template="$PWD/baseline/website/static/examples/$file"
    if [[ "$TARGET" == runner-opentofu ]]; then
      # The v0.8.5 quickstart also contains RBAC and storage documents.
      sed -n '/^apiVersion: argoproj.io/,$p' "$template" > "$RUNNER_TEMP/workflow.yaml"
      template="$RUNNER_TEMP/workflow.yaml"
    fi
    grep -Fq "ghcr.io/iacstack/iacstack-$TARGET:v0.8.5" "$template"
    "${run[@]}" -v "$template:/workflow.yaml:ro" "$config" -euc '
      iacstack contract validate /workflow.yaml
      iacstack contract test /workflow.yaml
    '
    ;;
esac

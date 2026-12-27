#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
# Published v0.8.0, commit 478c17753f345c433a70c9d697fb281af1e3e4d7.
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0 \
  --destination "$RUNNER_TEMP" 2>&1 | tee "$RUNNER_TEMP/chart-080.log"
grep -Fx 'Digest: sha256:fa5a0f76beb0fa15b51af09e44c00f3f7b76935824456d356eef9fbdc37e90df' "$RUNNER_TEMP/chart-080.log"
while read -r name digest; do
  ref="ghcr.io/iacstack/iacstack-$name@sha256:$digest"
  docker pull --platform linux/amd64 "$ref"
  docker inspect "$ref" | jq -e '.[0].Config.Labels |
    .["org.opencontainers.image.revision"] == "478c17753f345c433a70c9d697fb281af1e3e4d7" and
    .["org.opencontainers.image.version"] == "v0.8.0"'
  docker tag "$ref" "iacstack-$name:v0.8.0"
done <<'PINS'
controller 4099de8904f3c1baf3bf553556862a82a720237153a85f1956ac2bc73d79402f
runner-terraform b402c4ea105698b2a8637fbd96fbc2d490401cf3bf5091575b2ce91cfa0031f5
runner-opentofu 9a06b968995dec6ff8374974d4c1f00cda2723517f6434268b80b9d1870cb3c4
PINS

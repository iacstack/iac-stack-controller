#!/usr/bin/env bash
# The previous controller and chart are the public, attested v0.5.0 artifacts.
set -euo pipefail
: "${LAB:?}" "${D:?}"
[[ "$LAB" == iacstack-rfc005-007-* && $(kubectl config current-context) == "kind-$LAB" ]]
review=licensing/artifact-reviews/v0.5.0-51421682820.json
old=ghcr.io/iacstack/iacstack-controller:v0.5.0
digest=$(jq -er '.digests.controller' "$review")
if ! docker image inspect "$old" >/dev/null 2>&1; then docker pull "$old"; fi
[[ $(docker image inspect "$old" --format '{{.Id}}') == "$digest" ]]
[[ $(docker image inspect "$old" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}') == $(jq -r '.candidateSHA' "$review") ]]
kind load docker-image "$old" --name "$LAB"
mkdir "$D/previous"
helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.5.0 --destination "$D/previous" 2>&1 |tee "$D/previous/chart-receipt"
grep -Fx "Digest: $(jq -er '.digests.chart' "$review")" "$D/previous/chart-receipt"
helm package "${QUALIFY_CHART:-charts/iacstack-controller}" --version 0.6.0 --app-version v0.6.0 --destination "$D"
python3 -Bu tests/e2e/parity/upgrade.py

#!/usr/bin/env bash
set -euo pipefail
: "${D:?}" "${LAB:?}" "${REV:?}"
test "$(kubectl config current-context)" = "kind-$LAB"
bash tests/e2e/parity/build.sh
tag="parity-runner:$LAB-$REV"
kind load docker-image "$tag" --name "$LAB"
node="$LAB-control-plane"
digest=$(docker exec "$node" ctr -n k8s.io images ls | awk -v tag="docker.io/library/$tag" '$1==tag{print $3}')
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
ref="docker.io/library/parity-runner@$digest"
docker exec "$node" ctr -n k8s.io images tag "docker.io/library/$tag" "$ref" || docker exec "$node" ctr -n k8s.io images ls -q | grep -Fx "$ref"
docker exec "$node" crictl inspecti "$ref" >/dev/null
echo "$ref" > "$D/runner"

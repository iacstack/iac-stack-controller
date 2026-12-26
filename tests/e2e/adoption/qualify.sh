#!/usr/bin/env bash
# One isolated lab per invocation. Only fixed assertion names go to the CI log.
set -euo pipefail
umask 077
exec 3>&1 >/dev/null 2>&1
cd "$(dirname "$0")/../../.."
unset IACSTACK_ARGO_URL IACSTACK_ARGO_TOKEN
export PYTHONDONTWRITEBYTECODE=1 KIND_EXPERIMENTAL_PROVIDER=docker
lab=$(mktemp -d "${RUNNER_TEMP:-/tmp}/iacstack-adoption.XXXXXXXXXX")
export KUBECONFIG="$lab/config" PATH="$lab:$PATH"
cluster="iacstack-adopt-$(cut -c1-12 /proc/sys/kernel/random/uuid)"
controller="adoption-controller:$cluster"
runner="adoption-runner:$cluster"
probe="adoption-check:$cluster"
owned=false
images=()
source_container=
phase=bootstrap

cleanup() {
  result=$1
  trap - EXIT INT TERM
  set +e
  if [[ "$phase" == bootstrap ]]; then
    printf 'FAIL case=bootstrap engine=argo binary=tofu child=none check=line_%d\n' "$2" >&3
  fi
  removed=true
  if "$owned"; then
    kind delete cluster --name "$cluster" --kubeconfig "$KUBECONFIG" || removed=false
    clusters=$(kind get clusters) || removed=false
    if grep -Fxq "$cluster" <<< "$clusters"; then removed=false; fi
    nodes=$(docker ps -aq --filter "label=io.x-k8s.kind.cluster=$cluster") || removed=false
    if [[ -n "$nodes" ]]; then removed=false; fi
  fi
  if [[ -n "$source_container" ]]; then docker rm "$source_container" || removed=false; fi
  for image in "${images[@]}"; do
    docker image rm "$image" || removed=false
    if docker image inspect "$image"; then removed=false; fi
  done
  rm -rf -- "${lab:?}" || removed=false
  if "$removed"; then
    echo 'PASS case=cleanup engine=argo binary=tofu child=none check=lab_removed' >&3
  else
    echo 'FAIL case=cleanup engine=argo binary=tofu child=none check=lab_removed' >&3
    result=1
  fi
  exit "$result"
}
trap 'cleanup "$?" "$LINENO"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Use the suite's pinned, checksum-verified Argo chart and the actual runner CLI.
PYTHONPATH=tests/e2e python3 -c 'from run import download_argo_chart; from pathlib import Path; import sys; download_argo_chart(Path(sys.argv[1]))' "$lab/argo.tgz"
clusters=$(kind get clusters)
if grep -Fxq "$cluster" <<< "$clusters"; then exit 1; fi
for tag in "$controller" "$runner" "$probe"; do
  if docker image inspect "$tag"; then exit 1; fi
done
docker build --target controller -t "$controller" .
images+=("$controller")
docker build --target runner-opentofu -t "$runner" .
images+=("$runner")
docker build -t "$probe" tests/e2e/adoption/check
images+=("$probe")
source_container=$(docker create "$runner")
docker cp "$source_container:/usr/local/bin/iacstack" "$lab/kubectl-iacstack"
chmod 700 "$lab/kubectl-iacstack"
docker rm "$source_container"
source_container=
[[ "$(kubectl iacstack version)" == "kubectl-iacstack dev" ]]

owned=true
kind create cluster --name "$cluster" --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 180s
[[ "$(kubectl config current-context)" == "kind-$cluster" ]]
kind load docker-image "$controller" "$runner" "$probe" --name "$cluster"
node="$cluster-control-plane"
# Bind the checker to the manifest the node actually loaded, never a mutable tag.
digest=$(docker exec "$node" ctr -n k8s.io images ls | awk -v tag="docker.io/library/$probe" '$1==tag{print $3}')
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
ref="docker.io/library/adoption-check@$digest"
docker exec "$node" ctr -n k8s.io images tag "docker.io/library/$probe" "$ref" ||
  docker exec "$node" crictl inspecti "$ref"
helm install argo-workflows "$lab/argo.tgz" -n argo-workflows --create-namespace \
  --set server.enabled=false --wait --timeout 5m
kubectl create namespace platform-system

phase=assertions
python3 tests/e2e/adoption/qualify.py "$cluster" "$ref" >&3

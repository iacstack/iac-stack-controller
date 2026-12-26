#!/usr/bin/env bash
# One disposable cluster shared by the two native, provider-free plan checks.
set -euo pipefail
umask 077
exec 3>&1 >/dev/null 2>&1
cd "$(dirname "$0")/../../../.."
unset IACSTACK_ARGO_URL IACSTACK_ARGO_TOKEN
export PYTHONDONTWRITEBYTECODE=1 KIND_EXPERIMENTAL_PROVIDER=docker
lab=$(mktemp -d "${RUNNER_TEMP:-/tmp}/iacstack-typed.XXXXXXXXXX")
export KUBECONFIG="$lab/config" PATH="$lab:$PATH"
cluster="iacstack-json-070-$(cut -c1-12 /proc/sys/kernel/random/uuid)"
controller="typed-controller:$cluster"
terraform="typed-terraform:$cluster"
tofu="typed-tofu:$cluster"
tfbase="typed-base-terraform:$cluster"
tofubase="typed-base-tofu:$cluster"
images=("$terraform" "$tofu" "$controller" "$tfbase" "$tofubase")
owned=false
building=false
source_container=
phase=setup

cleanup() {
  result=$1
  trap - EXIT INT TERM
  set +e
  if [[ "$phase" == setup ]]; then
    printf 'FAIL case=setup engine=mixed binary=both child=none check=line_%d\n' "$2" >&3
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
  if "$building"; then
    for image in "${images[@]}"; do
      if docker image inspect "$image"; then docker image rm "$image" || removed=false; fi
      if docker image inspect "$image"; then removed=false; fi
    done
  fi
  rm -rf -- "${lab:?}" || removed=false
  if "$removed"; then
    echo 'PASS case=cleanup engine=mixed binary=both child=none check=lab_removed' >&3
  else
    echo 'FAIL case=cleanup engine=mixed binary=both child=none check=lab_removed' >&3
    result=1
  fi
  exit "$result"
}
trap 'cleanup "$?" "$LINENO"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Same pinned installations as the existing adoption and Tekton parity labs.
PYTHONPATH=tests/e2e python3 -c 'from run import download_argo_chart; from pathlib import Path; import sys; download_argo_chart(Path(sys.argv[1]))' "$lab/argo.tgz"
curl --retry 3 -fsSL https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o "$lab/tekton.yaml"
echo "029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f  $lab/tekton.yaml" | sha256sum -c -
clusters=$(kind get clusters)
[[ -z "$clusters" ]]
for tag in "${images[@]}"; do
  if docker image inspect "$tag"; then exit 1; fi
done
building=true
docker build --target controller -t "$controller" .
docker build --target e2e-runner-terraform -t "$tfbase" .
docker build --target e2e-runner-opentofu -t "$tofubase" .
fixture=examples/typed-inputs
docker build --network=none --build-arg RUNNER="$tfbase" -t "$terraform" "$fixture"
docker build --network=none --build-arg RUNNER="$tofubase" -t "$tofu" "$fixture"
source_container=$(docker create "$terraform")
docker cp "$source_container:/usr/local/bin/iacstack" "$lab/kubectl-iacstack"
chmod 700 "$lab/kubectl-iacstack"
docker rm "$source_container"
source_container=
[[ "$(kubectl iacstack version)" == "kubectl-iacstack dev" ]]

owned=true
kind create cluster --name "$cluster" --image kindest/node:v1.35.0 --kubeconfig "$KUBECONFIG" --wait 180s
[[ "$(kubectl config current-context)" == "kind-$cluster" ]]
kind load docker-image "$controller" "$terraform" "$tofu" --name "$cluster"
helm install argo-workflows "$lab/argo.tgz" -n argo-workflows --create-namespace \
  --set server.enabled=false --wait --timeout 5m
kubectl apply --server-side -f "$lab/tekton.yaml"
for name in tekton-pipelines-controller tekton-pipelines-webhook; do
  kubectl -n tekton-pipelines rollout status "deployment/$name" --timeout=240s
done
kubectl create -f "$fixture/bootstrap.yaml"
helm install iacstack-controller charts/iacstack-controller -n platform-system --create-namespace \
  -f "$fixture/values.yaml" --set image.repository=typed-controller --set-string image.tag="$cluster" \
  --set image.pullPolicy=Never --wait --timeout 5m
echo 'PASS case=setup engine=mixed binary=both child=none check=both_ready' >&3

# Collect both independent outcomes even if one runner rejects its fixture.
phase=assertions
status=0
smoke=tests/e2e/adoption/typed/smoke.py
python3 -B "$smoke" --cluster "$cluster" --engine argo --image "$terraform" >&3 || status=1
python3 -B "$smoke" --cluster "$cluster" --engine tekton --image "$tofu" >&3 || status=1
exit "$status"

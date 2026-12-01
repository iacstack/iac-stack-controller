#!/usr/bin/env bash
set -euo pipefail
VERSION="${VERSION:?Set VERSION, e.g. v0.1.0-alpha.2}"
ENGINE="${ENGINE:?Set ENGINE to tofu or terraform}"
SITE="${SITE:-https://iacstack.github.io/iac-stack-controller}"
[[ "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-(alpha|beta|rc)\.[0-9]+)?$ ]]
case "$ENGINE" in tofu) runner=opentofu;; terraform) runner=terraform;; *) exit 2;; esac
work="$(mktemp -d)"
export KUBECONFIG="$work/kubeconfig"
cluster="iacstack-acceptance-$ENGINE-$$"
diag="${DIAGNOSTICS:-$PWD/acceptance-diagnostics}"
mkdir -p "$diag"
diag="$(cd "$diag" && pwd)"
cleanup() {
  rc=$?
  trap - EXIT
  kubectl --request-timeout=10s -n platform-system get iacstacks -o yaml > "$diag/stacks.yaml" 2>&1 || true
  kubectl --request-timeout=10s -n argo-workflows get workflows -o yaml > "$diag/workflows.yaml" 2>&1 || true
  kubectl --request-timeout=10s get events -A --sort-by=.lastTimestamp > "$diag/events.txt" 2>&1 || true
  kubectl --request-timeout=10s -n argo-workflows get pods -o wide > "$diag/pods.txt" 2>&1 || true
  kind delete cluster --name "$cluster" || true
  rm -rf "$work"
  exit "$rc"
}
trap cleanup EXIT
cd "$work"
chart=oci://ghcr.io/iacstack/charts/iacstack-controller
# Unauthenticated pull: the test runner must not use a GHCR token.
export DOCKER_CONFIG="$work/docker-config" HELM_REGISTRY_CONFIG="$work/helm-registry.json"
mkdir -p "$DOCKER_CONFIG"
helm pull "$chart" --version "${VERSION#v}"
docker pull "ghcr.io/iacstack/iacstack-controller:$VERSION"
docker pull "ghcr.io/iacstack/iacstack-runner-$runner:$VERSION"
for file in controller-config.yaml workflow.yaml stack.yaml; do
  curl -fsSL --retry 3 "${SITE%/}/examples/quickstart/$file" -o "$file"
done
for file in workflow.yaml controller-values.yaml auto.yaml manual.yaml deny.yaml; do
  curl -fsSL --retry 3 "${SITE%/}/examples/consumer/$file" -o "consumer-$file"
done
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG"
helm upgrade --install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm --version 2.0.18 --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
helm upgrade --install iacstack-controller "$chart" --version "${VERSION#v}" --namespace platform-system --create-namespace --values controller-config.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-$runner:$VERSION|;s|value: tofu|value: $ENGINE|" workflow.yaml > workflow-release.yaml
grep -Fq "ghcr.io/iacstack/iacstack-runner-$runner:$VERSION" workflow-release.yaml
grep -Eq "^[[:space:]]+value: $ENGINE[[:space:]]*$" workflow-release.yaml
if grep -Fq "iacstack-runner-opentofu:local" workflow-release.yaml; then echo "Local runner tag remains" >&2; exit 1; fi
kubectl apply -f workflow-release.yaml
stack_json() { kubectl -n platform-system get iacstack "$1" -o json; }
wait_result() {
  local name="$1" result="$2" after="$3" reason="${4:-}" deadline=$((SECONDS+600))
  while (( SECONDS < deadline )); do
    if stack_json "$name" | jq -e --arg result "$result" --arg reason "$reason" --argjson after "$after" '.status.execution | (.sequence // 0) > $after and .finishedAt != null and .result == $result and ($reason == "" or .reason == $reason)' >/dev/null; then
      echo "PASS $name -> $result $reason"; return 0
    fi
    sleep 4
  done
  stack_json "$name"; return 1
}
sequence() { stack_json "$1" | jq -er '.status.execution.sequence'; }
expect_message() {
  test "$(kubectl -n iacstack-quickstart get cm "$1" -o jsonpath='{.data.message}')" = "$2"
}
expect_absent() { test -z "$(kubectl -n iacstack-quickstart get cm "$1" --ignore-not-found -o name)"; }
approve() {
  local name="$1" decision="$2" after="$3" deadline=$((SECONDS+600)) workflow node
  while (( SECONDS < deadline )); do
    workflow="$(stack_json "$name" | jq -r --argjson after "$after" 'select((.status.execution.sequence // 0) > $after) | .status.execution.workflow // empty')" || { sleep 4; continue; }
    if [[ -n "$workflow" ]]; then
      node="$(kubectl -n argo-workflows get workflow "$workflow" -o json | jq -r '[.status.nodes // {} | to_entries[] | select(.value.type=="Suspend" and .value.phase=="Running") | .key][0] // empty')" || { sleep 4; continue; }
      if [[ -n "$node" ]]; then
        expect_absent "$name"
        kubectl -n argo-workflows exec deployment/argo-workflows-server -- argo -n argo-workflows node set "$workflow" --node-field-selector "id=$node,phase=Running" --output-parameter "approval=$decision" --phase Succeeded
        return
      fi
    fi
    sleep 4
  done
  return 1
}
kubectl apply -f stack.yaml
wait_result hello-stack Ready 0 Verified
expect_message hello-stack "Hello from IaCStack"
first="$(sequence hello-stack)"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"inputs":{"message":"IaCStack reconciled"}}}'
wait_result hello-stack Ready "$first" Verified
expect_message hello-stack "IaCStack reconciled"
echo "PASS Getting started and Direct apply"
# Use the documented published workflow rather than a development fixture.
sed -E "s|ghcr.io/iacstack/iacstack-runner-opentofu:v[0-9]+\.[0-9]+\.[0-9]+(-[a-z]+\.[0-9]+)?|ghcr.io/iacstack/iacstack-runner-$runner:$VERSION|g;s|name: IAC_ENGINE, value: tofu|name: IAC_ENGINE, value: $ENGINE|g" consumer-workflow.yaml > governed-release.yaml
grep -Fq "ghcr.io/iacstack/iacstack-runner-$runner:$VERSION" governed-release.yaml
grep -Fq "name: IAC_ENGINE, value: $ENGINE" governed-release.yaml
if [[ "$ENGINE" == terraform ]] && grep -Fq "iacstack-runner-opentofu:" governed-release.yaml; then echo "Unexpected OpenTofu runner in Terraform test" >&2; exit 1; fi
kubectl apply -f governed-release.yaml
helm upgrade iacstack-controller "$chart" --version "${VERSION#v}" --namespace platform-system --values consumer-controller-values.yaml --wait --timeout 4m
kubectl apply -f consumer-auto.yaml -f consumer-manual.yaml -f consumer-deny.yaml
wait_result consumer-auto Ready 0 Verified
expect_message consumer-auto "Hello from auto"
wait_result consumer-deny ReconcileBlocked 0 ExecutionBlocked
stack_json consumer-deny | jq -e '.status.result.reason == "PolicyDenied"' >/dev/null
expect_absent consumer-deny
approve consumer-manual Reject 0
wait_result consumer-manual ReconcileBlocked 0 ExecutionBlocked
stack_json consumer-manual | jq -e '.status.result.reason == "ApprovalRejected"' >/dev/null
expect_absent consumer-manual
first="$(sequence consumer-manual)"
kubectl -n platform-system patch iacstack consumer-manual --type merge -p '{"spec":{"inputs":{"message":"Approved change"}}}'
approve consumer-manual Approve "$first"
wait_result consumer-manual Ready "$first" Verified
expect_message consumer-manual "Approved change"
echo "PASS Manual approval and OPA governance"

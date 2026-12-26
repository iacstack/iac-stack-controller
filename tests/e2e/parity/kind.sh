#!/usr/bin/env bash
# Dedicated Kind only. Calling environment never supplies a kubeconfig.
set -euo pipefail
cd "$(dirname "$0")/../../.."
: "${LAB:?}" "${D:?}"
[[ $LAB =~ ^iacstack-rfc005-007-[a-z0-9-]{4,30}$ && ${D##*/} == "$LAB" ]]
export KUBECONFIG="$D/kubeconfig" PATH="$D:$PATH"
p=tests/e2e/parity
lab_images() {
  docker images --format '{{.Repository}}:{{.Tag}}' | awk -v lab="$LAB" '
    $0 ~ "^parity-(controller|e2e-runner-terraform|e2e-runner-opentofu|artifacts):" lab "$" ||
    $0 ~ "^parity-runner:" lab "-[a-z0-9]+$" {print}'
}
if [[ ${1:-} == down ]]; then
  [[ -f "$D/created" && $(cat "$D/created") == "$LAB" ]]
  clusters=$(kind get clusters)
  if grep -Fxq "$LAB" <<<"$clusters"; then
    if [[ ! -s "$KUBECONFIG" ]]; then
      kind get kubeconfig --name "$LAB" >"$KUBECONFIG"
    fi
    [[ $(kubectl config current-context) == "kind-$LAB" ]]
    kind delete cluster --name "$LAB" --kubeconfig "$KUBECONFIG"
  fi
  clusters=$(kind get clusters)
  if grep -Fxq "$LAB" <<<"$clusters"; then exit 3; fi
  rm -f -- "$KUBECONFIG"
  owned=$(lab_images)
  while read -r ref; do
    if [[ -n "$ref" ]]; then docker image rm "$ref" >/dev/null; fi
  done <<<"$owned"
  remaining=$(lab_images)
  [[ -z "$remaining" ]]
  exit 0
fi
[[ ${1:-} == argo || ${1:-} == tekton ]]
[[ ! -e "$KUBECONFIG" && ! -f "$D/created" ]]
mkdir -p "$D"
clusters=$(kind get clusters)
if grep -Fxq "$LAB" <<<"$clusters"; then exit 2; fi
existing=$(lab_images)
[[ -z "$existing" ]]
echo "$LAB" >"$D/created"
for target in controller e2e-runner-terraform e2e-runner-opentofu; do
  docker build -t "parity-$target:$LAB" --target "$target" .
done
docker build -t "parity-artifacts:$LAB" -f tests/e2e/artifacts.Dockerfile tests/e2e
id=$(docker create "parity-e2e-runner-terraform:$LAB")
trap 'docker rm "$id" >/dev/null' EXIT
docker cp "$id:/usr/local/bin/iacstack" "$D/iacstack"
docker rm "$id"
trap - EXIT
cp "$D/iacstack" "$D/kubectl-iacstack"
chmod +x "$D"/{iacstack,kubectl-iacstack}
[[ $(kubectl iacstack version) == "kubectl-iacstack dev" ]]
kind create cluster --name "$LAB" --image kindest/node:v1.35.0 --wait 180s --kubeconfig "$KUBECONFIG"
test "$(kubectl config current-context)" = "kind-$LAB"
for ns in production iacstack-execution iacstack-quickstart; do kubectl create namespace "$ns"; done
if [[ $1 == tekton ]]; then
  curl --retry 3 -fsSL https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml -o "$D/tekton.yaml"
  echo "029c8400e42d0fcd4fc669140d382af1f1d8ae86202b710d6197ae22bd48be5f  $D/tekton.yaml" | sha256sum -c -
  kubectl apply --server-side -f "$D/tekton.yaml"
  for name in tekton-pipelines-controller tekton-pipelines-webhook; do
    kubectl -n tekton-pipelines rollout status "deployment/$name" --timeout=240s
  done
else
  PYTHONPATH=tests/e2e python3 -c 'from run import *; download_argo_chart(Path(sys.argv[1]))' "$D/argo.tgz"
  cat >"$D/argo-env.yaml" <<'END'
executor:
  env: &local
    - {name: AWS_ACCESS_KEY_ID, value: iacstack-local}
    - {name: AWS_SECRET_ACCESS_KEY, value: iacstack-local-artifacts}
    - {name: AWS_REGION, value: us-east-1}
    - {name: AWS_EC2_METADATA_DISABLED, value: "true"}
server:
  extraEnv: *local
END
  umask 077
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=localhost" \
    -addext 'subjectAltName=IP:127.0.0.1,DNS:localhost' -keyout "$D/key" -out "$D/ca.crt" 2>/dev/null
  kubectl -n iacstack-execution create secret tls argo-server-tls --cert="$D/ca.crt" --key="$D/key"
  rm -f "$D/key"
  umask 022
  helm install argo-workflows "$D/argo.tgz" -n iacstack-execution -f tests/e2e/fixtures/argo-values.yaml \
    -f "$D/argo-env.yaml" --set 'controller.extraEnv[0].name=DEFAULT_REQUEUE_TIME' --set 'controller.extraEnv[0].value=1s' --wait --timeout=5m
  ns=iacstack-execution
  kubectl -n "$ns" create role argo-server-cert --resource=secrets --resource-name=argo-server-tls --verb=get
  kubectl -n "$ns" create rolebinding argo-server-cert --role=argo-server-cert --serviceaccount="$ns:$(kubectl -n "$ns" get deploy/argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}')"
  kubectl -n "$ns" patch deploy argo-workflows-server --type=json -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--tls-certificate-secret-name=argo-server-tls"}]'
  kubectl -n "$ns" rollout status deployment/argo-workflows-server --timeout=100s
fi
kind load docker-image "parity-controller:$LAB" "parity-artifacts:$LAB" --name "$LAB"
REV=base bash "$p/load.sh"
if [[ ${QUALIFY_UPGRADE:-0} == 1 ]]; then
  [[ $1 == argo ]]
  bash "$p/upgrade.sh"
else
  kubectl apply -f config/crd
fi
kubectl apply -f examples/tekton/rbac.yaml
if [[ $1 == tekton ]]; then python3 -B "$p/lab.py" --engine "${PARITY_BINARY:-terraform}" setup; fi

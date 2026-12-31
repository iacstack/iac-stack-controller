#!/usr/bin/env bash
# One local Argo/Terraform case, built from the committed candidate only.
set -euo pipefail
cd "$(dirname "$0")/../../.."
[[ $(uname -sm) == "Linux x86_64" ]]
for tool in docker kubectl kind helm git python3 openssl tar; do command -v "$tool" >/dev/null; done
python3 -c 'import yaml'
[[ -z ${DOCKER_CONTEXT:-} ]] || { echo "Unset DOCKER_CONTEXT and use a local Unix socket" >&2; exit 2; }
export DOCKER_HOST=${DOCKER_HOST:-unix:///var/run/docker.sock} KIND_EXPERIMENTAL_PROVIDER=docker
[[ "$DOCKER_HOST" == unix:///* && -S ${DOCKER_HOST#unix://} ]]
info=$(docker info --format '{{json .SecurityOptions}} {{.CgroupDriver}}')
if [[ $info == *rootless*" none" ]] && ! systemctl --user is-active docker.service >/dev/null 2>&1; then
  echo 'Rootless Docker needs delegated cgroups for Kind (Delegate=yes). See https://kind.sigs.k8s.io/docs/user/rootless/' >&2
  exit 2
fi
unset QUALIFY_UPGRADE KUBERNETES_MASTER KUBECONFIG
export LAB="iacstack-rfc005-007-s091-$(openssl rand -hex 6)"
root=$(mktemp -d)
export D="$root/$LAB" DRIVER=argo PARITY_BINARY=terraform IACSTACK_INSTALLATION_NAMESPACE=production
export KUBECONFIG="$D/kubeconfig" PATH="$D:$PATH"
CANDIDATE=$(git rev-parse HEAD)
export CANDIDATE
mkdir -p "$D/tree"
cleanup() {
  if [[ -f $D/created ]]; then
    [[ $(cat "$D/created") == "$LAB" ]]
    bash tests/e2e/parity/kind.sh down
    test ! -e "$KUBECONFIG"
    echo "CLEANUP PASS $LAB"
  fi
  cd /
  rm -rf -- "$root"
}
trap cleanup EXIT
echo "candidate $CANDIDATE local Kind $LAB"
git archive "$CANDIDATE" | tar -x -C "$D/tree"
cd "$D/tree"
python3 -B tests/e2e/platform/prepare.py
bash tests/e2e/parity/kind.sh argo
[[ $(kubectl config current-context) == "kind-$LAB" ]]
python3 -Bu tests/e2e/platform/status_091.py

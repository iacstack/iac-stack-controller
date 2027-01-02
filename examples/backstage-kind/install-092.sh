#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Install one engine and both Kind workflows on a fresh, single-node cluster.
set -euo pipefail
cd "$(dirname "$0")/../.."
engine=${1:-}
cluster=iacstack-backstage
if [[ $(kubectl config current-context) != "kind-$cluster" ]]; then
  echo "Select the dedicated kind-$cluster context first." >&2
  exit 1
fi
kubectl get storageclass standard
tf=website/static/examples/terraform-nginx
case "$engine" in
  argo)
    helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
      -n argo --create-namespace --wait
    ;;
  tekton)
    kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
    kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
      deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
    kubectl create namespace tekton
    tf="$tf/tekton"
    ;;
  *) echo "Usage: $0 argo|tekton" >&2; exit 2 ;;
esac

VERSION=v0.9.2
docker build -t iacstack-ansible-runner:"${VERSION#v}" - < examples/ansible-nginx/Dockerfile.092
kind load docker-image iacstack-ansible-runner:"${VERSION#v}" --name "$cluster"
values="examples/backstage-kind/$engine/values.yaml"
if [[ "$engine" == tekton ]]; then values="examples/backstage-kind/tekton/values-092.yaml"; fi
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f "$values"
ansible="website/static/examples/ansible-kind/$engine"
kubectl apply -f "$tf/resources.yaml" -f "website/static/examples/v0.9.2/${tf#website/static/examples/}/workflow.yaml" \
  -f "$ansible/resources.yaml" -f "website/static/examples/v0.9.2/ansible-kind/$engine/workflow.yaml"
kubectl -n "$engine" rollout status deployment/ansible-web --timeout=3m

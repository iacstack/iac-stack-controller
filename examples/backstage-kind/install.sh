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

docker build -t iacstack-ansible-runner:0.8.5 - < examples/ansible-nginx/Dockerfile
kind load docker-image iacstack-ansible-runner:0.8.5 --name "$cluster"
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n iacstack-system --create-namespace --wait \
  -f "examples/backstage-kind/$engine/values.yaml"
ansible="website/static/examples/ansible-kind/$engine"
kubectl apply -f "$tf/resources.yaml" -f "$tf/workflow.yaml" \
  -f "$ansible/resources.yaml" -f "$ansible/workflow.yaml"
kubectl -n "$engine" rollout status deployment/ansible-web --timeout=3m

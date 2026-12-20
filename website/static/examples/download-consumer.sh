#!/usr/bin/env bash
set -euo pipefail

# Download the public consumer example into ./consumer/.
base="${IACSTACK_EXAMPLE_SITE:-https://iacstack.io}"
bundle="consumer"
for file in \
  'auto.yaml' \
  'controller-values.yaml' \
  'deny.yaml' \
  'kustomization.yaml' \
  'kustomize-argo.yaml' \
  'manual.yaml' \
  'policies/policy.rego' \
  'scripts/apply.sh' \
  'scripts/authorize.sh' \
  'scripts/plan.sh' \
  'scripts/progress.sh' \
  'workflow.yaml'; do
  target="$bundle/$file"
  mkdir -p -- "$(dirname -- "$target")"
  curl --fail --silent --show-error --location --retry 3 "${base%/}/examples/$bundle/$file" --output "$target"
done

#!/usr/bin/env bash
set -euo pipefail

# Download the public kind-lab example into ./kind-lab/.
base="${IACSTACK_EXAMPLE_SITE:-https://iacstack.io}"
bundle="kind-lab"
for file in \
  'controller-values.yaml' \
  'manual-workflow.yaml' \
  'manual.yaml'; do
  target="$bundle/$file"
  mkdir -p -- "$(dirname -- "$target")"
  curl --fail --silent --show-error --location --retry 3 "${base%/}/examples/$bundle/$file" --output "$target"
done

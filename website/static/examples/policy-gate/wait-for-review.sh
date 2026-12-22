#!/usr/bin/env bash
# Wait for the current intent and its actual native Argo review node.
set -euo pipefail
stack=${1:?Usage: wait-for-review.sh STACK GENERATION}
generation=${2:?Supply the generation returned by the patch}
kubectl -n platform-system wait "iacstack/$stack" \
  --for="jsonpath={.status.execution.intent.generation}=$generation" --timeout=300s >&2
kubectl -n platform-system wait "iacstack/$stack" \
  --for=jsonpath='{.status.execution.phase}'=Waiting --timeout=300s >&2
workflow=$(kubectl -n platform-system get iacstack "$stack" -o jsonpath='{.status.execution.workflow}')
deadline=$((SECONDS + 300))
while (( SECONDS < deadline )); do
  if kubectl -n argo-workflows get workflow "$workflow" \
      -o jsonpath='{range .status.nodes.*}{.templateName}{" "}{.type}{" "}{.phase}{"\n"}{end}' |
      grep -Fxq 'review Suspend Running'; then
    printf '%s\n' "$workflow"
    exit 0
  fi
  sleep 2
done
echo 'The current review node did not become ready; inspect status before continuing.' >&2
exit 1

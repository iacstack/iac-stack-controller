#!/usr/bin/env bash
set -euo pipefail
assets="$(dirname -- "$0")"
case "${1:-}:${2:-}:${3:-}" in
  --arg:mode:plan) page="$assets/plan-review.html" ;;
  --arg:mode:policy) page="$assets/opa-decision.html" ;;
  *) printf '%s\n' 'Usage: render-report.sh --arg mode plan|policy [jq metadata arguments]' >&2; exit 2 ;;
esac

# stdin is the plan JSON or the policy decision; stdout is the rendered report.
exec jq -er "$@" \
  --rawfile page "$page" --rawfile layout "$assets/layout.html" \
  --rawfile styles "$assets/report.css" --rawfile metadata "$assets/metadata-item.html" \
  --rawfile resource "$assets/plan-resource.html" --rawfile no_changes "$assets/plan-no-changes.html" \
  -f "$assets/report.jq"

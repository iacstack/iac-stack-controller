set -euo pipefail
MODE=policy
printf '"%s"' "$DECISION" | bash /review/render-report.sh --arg mode "$MODE" --arg stack "$STACK" --arg environment "$ENVIRONMENT" --arg engine "$ENGINE_LABEL" \
  --arg version "$VERSION" --arg operation "$OPERATION" --arg execution "$WORKFLOW_UID" --arg revision "$REVISION" \
  --arg workflow "$WORKFLOW" --arg generated "$(date -u +%FT%TZ)" --arg fingerprint "$FINGERPRINT" \
  --arg policy_revision "${POLICY_REVISION:-}" > /tmp/policy-review.html

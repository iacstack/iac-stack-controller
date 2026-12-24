#!/usr/bin/env bash
# Upload only allowlisted diagnostic files; GitHub receives static result labels.
set -euo pipefail
: "${EKS_TEST_OUTPUT_DIR:?}" "${EKS_PUBLIC_RESULTS:?}" "${GITHUB_STEP_SUMMARY:?}" "${OUTCOME:?}"
case "$OUTCOME" in success|failure|cancelled) ;; *) exit 2;; esac
printf '### AWS lab: %s\n\nOperation outcome: **%s**.\n\n' "$EKS_OPERATION" "$OUTCOME" >> "$GITHUB_STEP_SUMMARY"
if [[ -f "$EKS_PUBLIC_RESULTS" ]]; then
  printf '| Scenario | Status |\n|---|---|\n' >> "$GITHUB_STEP_SUMMARY"
  while IFS=$'\t' read -r label result; do
    # Accept only machine result tokens, never free-form output from a workload.
    [[ $label =~ ^[a-z][a-z0-9-]{1,60}$ && $result =~ ^(PASS|FAIL|NOT_RUN)$ ]] || continue
    printf '| %s | %s |\n' "$label" "$result" >> "$GITHUB_STEP_SUMMARY"
  done < "$EKS_PUBLIC_RESULTS"
fi
if [[ "$OUTCOME" == failure && -s "$EKS_TEST_OUTPUT_DIR/cfn-events.json" ]]; then
  python3 tests/eks/diagnostics.py "$EKS_TEST_OUTPUT_DIR/cfn-events.json" >> "$GITHUB_STEP_SUMMARY" 2>/dev/null || :
  printf '\n' >> "$GITHUB_STEP_SUMMARY"
fi
if [[ "$EKS_OPERATION" == test && "$OUTCOME" == failure ]]; then
  for engine in terraform tofu; do
    for evidence in suite.log diagnostics.json failed-pods.log; do
      file="$EKS_TEST_OUTPUT_DIR/$engine/$evidence"
      [[ -s "$file" ]] || continue
      case "$evidence" in suite.log) mode=suite;; diagnostics.json) mode=status;; failed-pods.log) mode=pods;; esac
      printf '\n#### %s: %s\n\n' "$engine" "$mode" >> "$GITHUB_STEP_SUMMARY"
      python3 tests/eks/diagnostics.py "$file" "$mode" >> "$GITHUB_STEP_SUMMARY" 2>/dev/null || :
      printf '\n' >> "$GITHUB_STEP_SUMMARY"
    done
  done
fi
prefix="s3://${EKS_LAB_BUCKET}/iacstack-eks-e2e/${EKS_SESSION_ID}/evidence/${EKS_TEST_RUN_ID}"
for name in session.log cfn.json cfn-events.json session.json terraform/suite.log tofu/suite.log terraform/controller.log tofu/controller.log terraform/diagnostics.json tofu/diagnostics.json terraform/failed-pods.log tofu/failed-pods.log v050-source-preflight.json v050-identity-preflight.json terraform/v050-ondemand.json terraform/v050-observability.json tofu/v050-ondemand.json tofu/v050-observability.json terraform/rfc.json tofu/rfc.json own-resources.json v050-inventory-before.json v050-inventory-after.json v050-inventory-archived.json v050-inventory-blocked.json; do
  [[ -f "$EKS_TEST_OUTPUT_DIR/$name" ]] || continue
  if ! aws s3 cp "$EKS_TEST_OUTPUT_DIR/$name" "$prefix/$name" --only-show-errors > /dev/null 2>&1; then
    echo 'Private diagnostics upload failed.' >&2
    exit 1
  fi
done
printf 'Detailed diagnostics were kept in the private lab bucket, not in public Actions artifacts.\n' >> "$GITHUB_STEP_SUMMARY"

#!/usr/bin/env bash
# Read one prior evidence file without changing the lab or exposing raw events.
set -euo pipefail
umask 077
: "${EKS_SESSION_ID:?}" "${EKS_EVIDENCE_RUN:?}" "${EKS_LAB_BUCKET:?}" "${AWS_ACCOUNT_ID:?}" "${EKS_TEST_OUTPUT_DIR:?}" "${GITHUB_STEP_SUMMARY:?}"
[[ "$EKS_SESSION_ID" =~ ^[a-z][a-z0-9-]{3,23}$ && "$EKS_EVIDENCE_RUN" =~ ^[0-9]{8,20}-[1-9][0-9]{0,2}$ ]]
[[ $(aws sts get-caller-identity --query Account --output text) == "$AWS_ACCOUNT_ID" ]]
file="$EKS_TEST_OUTPUT_DIR/private-cfn-events.json"
key="iacstack-eks-e2e/$EKS_SESSION_ID/evidence/$EKS_EVIDENCE_RUN/cfn-events.json"
printf '### AWS lab: read-only diagnostics\n\nSource run: `%s`.\n\n' "$EKS_EVIDENCE_RUN" >> "$GITHUB_STEP_SUMMARY"
if ! aws s3api get-object --bucket "$EKS_LAB_BUCKET" --key "$key" --expected-bucket-owner "$AWS_ACCOUNT_ID" "$file" >/dev/null 2>&1; then
  echo 'Private evidence could not be read for this run and session.' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
if ! python3 tests/eks/diagnostics.py "$file" >> "$GITHUB_STEP_SUMMARY" 2>/dev/null; then
  echo 'Private evidence could not be parsed.' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
printf '\nThe raw event file was not copied to GitHub.\n' >> "$GITHUB_STEP_SUMMARY"

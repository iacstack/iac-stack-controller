#!/usr/bin/env bash
# Read one prior evidence file without changing the lab or exposing raw events.
set -euo pipefail
umask 077
: "${EKS_SESSION_ID:?}" "${EKS_EVIDENCE_RUN:?}" "${EKS_LAB_BUCKET:?}" "${AWS_ACCOUNT_ID:?}" "${EKS_TEST_OUTPUT_DIR:?}" "${GITHUB_STEP_SUMMARY:?}"
[[ "$EKS_SESSION_ID" =~ ^[a-z][a-z0-9-]{3,23}$ && "$EKS_EVIDENCE_RUN" =~ ^[0-9]{8,20}-[1-9][0-9]{0,2}$ ]]
case "${EKS_EVIDENCE_KIND:-cloudformation}" in
  cloudformation) suffix=cfn-events.json; mode=cloudformation ;;
  session-log) suffix=session.log; mode=session ;;
  tofu-suite) suffix=tofu/suite.log; mode=suite ;;
  tofu-status) suffix=tofu/diagnostics.json; mode=status ;;
  tofu-pods) suffix=tofu/failed-pods.log; mode=pods ;;
  terraform-suite) suffix=terraform/suite.log; mode=suite ;;
  terraform-status) suffix=terraform/diagnostics.json; mode=status ;;
  terraform-pods) suffix=terraform/failed-pods.log; mode=pods ;;
  *) exit 2 ;;
esac
[[ $(aws sts get-caller-identity --query Account --output text) == "$AWS_ACCOUNT_ID" ]]
file="$EKS_TEST_OUTPUT_DIR/private-evidence"
key="iacstack-eks-e2e/$EKS_SESSION_ID/evidence/$EKS_EVIDENCE_RUN/$suffix"
printf '### AWS lab: read-only diagnostics\n\nSource run: `%s`.\n\n' "$EKS_EVIDENCE_RUN" >> "$GITHUB_STEP_SUMMARY"
if ! aws s3api get-object --bucket "$EKS_LAB_BUCKET" --key "$key" --expected-bucket-owner "$AWS_ACCOUNT_ID" "$file" >/dev/null 2>&1; then
  echo 'Private evidence could not be read for this run and session.' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
if ! python3 tests/eks/diagnostics.py "$file" "$mode" >> "$GITHUB_STEP_SUMMARY" 2>"$EKS_TEST_OUTPUT_DIR/classification"; then
  echo 'Private evidence could not be parsed.' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
if [[ $mode == status ]]; then
  grep -Ex -- '- Tekton (plan|apply) (completed|failed \((generic|configuration|permission|missing executable|killed|termination|other)\))\.' "$EKS_TEST_OUTPUT_DIR/classification" || :
fi
printf '\nThe raw evidence was not copied to GitHub.\n' >> "$GITHUB_STEP_SUMMARY"

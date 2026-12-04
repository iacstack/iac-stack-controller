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
  # Emit static labels only; resource reasons may contain sensitive AWS details.
  jq -r '
    [.StackEvents[]? | select(.ResourceStatus == "CREATE_FAILED")
      | (.ResourceStatusReason // "") as $reason
      | select(($reason | test("resource creation cancell?ed"; "i")) | not)
      | (if .ResourceType == "AWS::EKS::Nodegroup" then "EKS node group"
         elif .ResourceType == "AWS::EKS::Cluster" then "EKS cluster"
         else "CloudFormation resource" end) as $component
      | (if $reason | contains("iam:GetRole") then
           if $reason | contains("role iacstack-e2e-eks-cluster") then "iam:GetRole denied for the lab cluster role"
           elif $reason | contains("role iacstack-e2e-eks-node") then "iam:GetRole denied for the lab node role"
           else "iam:GetRole denied" end
         elif $reason | contains("iam:PassRole") then "iam:PassRole denied"
         elif $reason | contains("not allowed in publicAccessCidrs") then "EKS rejected the API endpoint CIDR"
         elif $reason | test("AccessDenied|not authorized"; "i") then "AWS authorization denied; see private evidence"
         else "creation failed; see private evidence" end) as $category
      | "- " + $component + ": " + $category] | unique[]
  ' "$EKS_TEST_OUTPUT_DIR/cfn-events.json" >> "$GITHUB_STEP_SUMMARY" 2>/dev/null || :
  printf '\n' >> "$GITHUB_STEP_SUMMARY"
fi
prefix="s3://${EKS_LAB_BUCKET}/iacstack-eks-e2e/${EKS_SESSION_ID}/evidence/${EKS_TEST_RUN_ID}"
for name in session.log cfn.json cfn-events.json session.json terraform/suite.log tofu/suite.log terraform/controller.log tofu/controller.log terraform/diagnostics.json tofu/diagnostics.json; do
  [[ -f "$EKS_TEST_OUTPUT_DIR/$name" ]] || continue
  if ! aws s3 cp "$EKS_TEST_OUTPUT_DIR/$name" "$prefix/$name" --only-show-errors > /dev/null 2>&1; then
    echo 'Private diagnostics upload failed.' >&2
    exit 1
  fi
done
printf 'Detailed diagnostics were kept in the private lab bucket, not in public Actions artifacts.\n' >> "$GITHUB_STEP_SUMMARY"

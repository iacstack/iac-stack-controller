#!/usr/bin/env bash
set -euo pipefail
mode="${1:?checkov or infracost}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
if [[ -n "${SITE:-}" ]]; then
  curl -fsSL "${SITE%/}/examples/aws-review/main.tf" -o main.tf
  curl -fsSL "${SITE%/}/examples/scripts/checkov-report.sh" -o checkov-report.sh
else
  cp "$root/website/static/examples/aws-review/main.tf" main.tf
  cp "$root/website/static/examples/scripts/checkov-report.sh" .
fi
export AWS_EC2_METADATA_DISABLED=true TF_IN_AUTOMATION=true
terraform init -input=false
terraform validate
terraform plan -input=false -out=review.tfplan
terraform show -json review.tfplan > review.plan.json
case "$mode" in
checkov)
  bash checkov-report.sh review.plan.json checkov-report.json
  jq -e 'any(.results.failed_checks[]; .check_id == "CKV_AWS_3")' checkov-report.json
  if jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' checkov-report.json; then
    echo "Expected encryption gate to block" >&2; exit 1
  fi
  terraform plan -input=false -var=volume_encrypted=true -out=encrypted.tfplan
  terraform show -json encrypted.tfplan > encrypted.plan.json
  bash checkov-report.sh encrypted.plan.json encrypted-report.json
  jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' encrypted-report.json
  echo "PASS Checkov plan-only advisory/block/fix"
  ;;
infracost)
  : "${INFRACOST_CLI_AUTHENTICATION_TOKEN:?Set the Infracost service token in the environment}"
  infracost scan review.plan.json --json > cost-20.json
  jq -e 'type == "object" or type == "array"' cost-20.json >/dev/null
  infracost inspect --file cost-20.json --summary
  terraform plan -input=false -var=volume_size_gib=40 -out=review-40.tfplan
  terraform show -json review-40.tfplan > review-40.plan.json
  infracost scan review-40.plan.json --json > cost-40.json
  jq -e 'type == "object" or type == "array"' cost-40.json >/dev/null
  infracost inspect --file cost-40.json --summary
  echo "PASS Infracost plan-only scan/inspect (verify numeric estimates in the summaries)"
  ;;
*) exit 2;;
esac

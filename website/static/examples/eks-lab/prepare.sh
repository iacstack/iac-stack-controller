#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  printf 'Usage: bash prepare.sh CLUSTER BUCKET\n' >&2
  exit 2
fi
cluster=$1 bucket=$2
cd "$(dirname "${BASH_SOURCE[0]}")"

context=$(kubectl config current-context)
selected=$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')
server=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
if [[ ! "$selected" =~ ^arn:aws:eks:([a-z]{2}-[a-z]+-[1-9][0-9]*):([0-9]{12}):cluster/(.+)$ ||
      "${BASH_REMATCH[3]:-}" != "$cluster" || -z "$server" ]]; then
  printf 'Select the AWS-generated kubeconfig context for the requested EKS cluster, then retry.\n' >&2
  exit 2
fi
region=${BASH_REMATCH[1]} expected_account=${BASH_REMATCH[2]}
account=$(aws --region "$region" sts get-caller-identity --query Account --output text)
if [[ "$account" != "$expected_account" ]]; then
  printf 'The AWS session and the selected EKS cluster are in different accounts.\n' >&2
  exit 2
fi

details=$(aws --region "$region" eks describe-cluster --name "$cluster" \
  --query 'cluster.[arn,resourcesVpcConfig.vpcId,endpoint]' --output text)
read -r arn vpc endpoint <<< "$details"
if [[ "$arn" != "$selected" || "${endpoint%/}" != "${server%/}" ]]; then
  printf 'The selected kubeconfig cluster does not match the AWS EKS cluster.\n' >&2
  exit 2
fi

bash render.sh "$region" "$account" "$vpc" "$bucket"
printf '%s\n' "$account" > rendered/aws-account
printf '%s\n' "$vpc" > rendered/vpc-id
printf '%s\n' "$region" > rendered/aws-region
printf 'Context: %s\nAccount: %s\nVPC: %s\nBucket: %s\nRendered lab files: rendered/\n' \
  "$context" "$account" "$vpc" "$bucket"

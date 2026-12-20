#!/usr/bin/env bash
# Run only in an authorized sandbox. Creates a Kubernetes identity/association, never an IAM role.
set -euo pipefail

if [[ $# != 3 ]]; then
  echo "Usage: bash connect-eks-identity.sh CLUSTER REGION EXISTING_ROLE_ARN" >&2
  exit 2
fi
cluster="$1"
region="$2"
role_arn="$3"
namespace="${IACSTACK_SANDBOX_NAMESPACE:-sandbox}"
service_account="${IACSTACK_RUNNER_SERVICE_ACCOUNT:-iacstack-aws-simple}"

command -v aws >/dev/null
command -v kubectl >/dev/null
[[ "$role_arn" =~ ^arn:aws(-[a-z-]+)?:iam::[0-9]{12}:role/.+ ]] || { echo "Expected an existing IAM role ARN." >&2; exit 2; }
kube_context="$(kubectl config current-context)"
endpoint="$(aws eks describe-cluster --cluster-name "$cluster" --region "$region" \
  --query 'cluster.endpoint' --output text)"
current_endpoint="$(kubectl --context "$kube_context" config view --minify \
  -o jsonpath='{.clusters[0].cluster.server}')"
if [[ -z "$endpoint" || "$endpoint" == None || "$endpoint" != "$current_endpoint" ]]; then
  echo "Current kubectl context does not point to the requested EKS cluster. Select the sandbox context first." >&2
  exit 1
fi
auto_mode="$(aws eks describe-cluster --cluster-name "$cluster" --region "$region" \
  --query 'cluster.computeConfig.enabled' --output text)"
if [[ "${auto_mode,,}" != true ]]; then
  agent="$(kubectl --context "$kube_context" -n kube-system get daemonset eks-pod-identity-agent \
    --ignore-not-found -o 'jsonpath={.status.numberReady}')"
  if [[ ! "$agent" =~ ^[1-9][0-9]*$ ]]; then
    echo "No ready EKS Pod Identity Agent was found. Ask the platform team to enable it on eligible runner nodes." >&2
    exit 1
  fi
fi

account="$(aws sts get-caller-identity --query Account --output text)"
cluster_arn="$(aws eks describe-cluster --cluster-name "$cluster" --region "$region" \
  --query 'cluster.arn' --output text)"
if [[ "$(cut -d: -f5 <<<"$role_arn")" != "$(cut -d: -f5 <<<"$cluster_arn")" ||
      "$account" != "$(cut -d: -f5 <<<"$cluster_arn")" ]]; then
  echo "Use an authorized AWS identity and an IAM role in the EKS cluster account." >&2
  exit 1
fi

association="$(aws eks list-pod-identity-associations --cluster-name "$cluster" --region "$region" \
  --namespace "$namespace" --service-account "$service_account" \
  --query 'associations[0].associationId' --output text)"
if [[ -n "$association" && "$association" != None ]]; then
  actual_role="$(aws eks describe-pod-identity-association --cluster-name "$cluster" --region "$region" \
    --association-id "$association" --query 'association.roleArn' --output text)"
  if [[ "$actual_role" != "$role_arn" ]]; then
    echo "An association already exists with another role; it was not changed." >&2
    exit 1
  fi
fi

if [[ -z "$(kubectl --context "$kube_context" get namespace "$namespace" --ignore-not-found -o name)" ]]; then
  kubectl --context "$kube_context" create namespace "$namespace"
fi
if [[ -z "$(kubectl --context "$kube_context" -n "$namespace" get serviceaccount "$service_account" --ignore-not-found -o name)" ]]; then
  kubectl --context "$kube_context" -n "$namespace" create serviceaccount "$service_account"
fi
irsa="$(kubectl --context "$kube_context" -n "$namespace" get serviceaccount "$service_account" \
  -o 'jsonpath={.metadata.annotations.eks\.amazonaws\.com/role-arn}')"
if [[ -n "$irsa" ]]; then
  echo "This ServiceAccount already uses IRSA. Use it directly with the chart instead of adding Pod Identity." >&2
  exit 1
fi
if [[ -z "$association" || "$association" == None ]]; then
  aws eks create-pod-identity-association --cluster-name "$cluster" --region "$region" \
    --namespace "$namespace" --service-account "$service_account" --role-arn "$role_arn" \
    --query 'association.associationId' --output text
fi

printf 'Helm values: awsSimple.namespace=%s awsSimple.serviceAccountName=%s\n' "$namespace" "$service_account"
echo "Association configured; launch a sandbox pod using this ServiceAccount to verify the AWS identity before applying a stack."

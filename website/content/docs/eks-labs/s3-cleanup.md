---
title: Advanced S3 lab – Clean up the manual EKS lab
description: Destroy only the lab security group, revoke permissions and remove the dedicated installations.
weight: 33
---

## Check the environment before cleanup {#eks-cleanup-preflight}

Return to the original operator identity and terminal. Use only the IDs saved during [setup]({{< relref "/docs/eks-labs/s3-setup" >}}). Stop on mismatch, an active run or an uncertain outcome.

```bash
set -eo pipefail
aws s3api head-bucket --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack status manual-approval-security-group -n platform-system
```

## 1. Destroy the group if created {#eks-destroy}

Skip this step after a rejected creation. Otherwise confirm the group ID and VPC, then request destruction. `Retain` leaves the group in AWS if you delete the stack first.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack manual-approval-security-group -n platform-system --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

[Review and approve the new plan]({{< relref "/docs/eks-labs/s3" >}}#review) only if it removes the exact group. Return here after approval. Wait for `Destroyed`.

## 2. Confirm closure and absence {#eks-verify-cleanup}

As operator, require confirmed destruction or rejected creation and zero matching groups. Keep state and permissions for investigation if a check fails.

```bash
kubectl iacstack status manual-approval-security-group -n platform-system
kubectl get iacstack manual-approval-security-group -n platform-system -o json | jq -e '
  .status | .execution.closure == "Confirmed" and
  (.execution.result == "Destroyed" or (.execution.intent.operation == "apply" and .result.reason == "ApprovalRejected"))'
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
```

Before revoking access, check for an active lock. If one remains, preserve the resources and investigate the operation.

```bash
test "$(aws s3api list-objects-v2 --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --prefix "states/manual-approval-security-group/terraform.tfstate.tflock" --query KeyCount --output text)" = 0
```

## 3. Remove the stack and runner permissions {#eks-revoke-runner}

Confirm ownership before each deletion. If setup stopped early, remove only what you created.

```bash
unset IACSTACK_ARGO_TOKEN
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl delete -f stack.yaml
kubectl delete -f workflow.yaml
kubectl delete -f "$LAB/quickstart-claim.yaml"
```

### Dedicated platform only {#platform-only}

Stop here if the platform was already prepared. Only remove installations and roles you created.

Delete the runner association and only the two inline policies created here. Stop if any other permissions remain.

```bash
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f "$LAB/quickstart-runner.yaml"
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3
test "$(aws iam list-role-policies --role-name "$ROLE_NAME" --query 'length(PolicyNames)' --output text)" = 0
test "$(aws iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'length(AttachedPolicies)' --output text)" = 0
aws iam delete-role --role-name "$ROLE_NAME"
```

## 4. Revoke the reader and uninstall {#eks-revoke-reader}

Check the dedicated reader identity before deleting it.

```bash
test "$(aws iam get-role --role-name "$READER_ROLE" --query Role.Arn --output text)" = "$READER_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$READER_ID" --query association.roleArn --output text)" = "$READER_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID"
aws iam delete-role-policy --role-name "$READER_ROLE" --policy-name lab-review
aws iam delete-role --role-name "$READER_ROLE"
```

Uninstall only these lab releases. Verify that both association IDs disappear.

```bash
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
aws s3api list-object-versions --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" --query 'length(Versions || `[]`)'
```

The original cluster, CRDs and versioned bucket remain. Charges continue. When retention allows it, abort incomplete multipart uploads and remove versions and delete markers **only from this lab bucket** in the S3 console, delete the empty bucket and confirm it is absent. Follow your platform process for the cluster.

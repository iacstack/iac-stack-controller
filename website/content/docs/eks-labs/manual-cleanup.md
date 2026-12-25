---
title: Clean up the manual EKS lab
description: Verify destruction before removing the state volume and revoke temporary access.
weight: 13
---

Return to the original operator identity and terminal. Use only the IDs saved during [setup]({{< relref "/docs/eks-labs/manual-setup" >}}). Stop on mismatch, an active run or an uncertain outcome.

```bash
set -eo pipefail
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$ARGO_NS" get pvc
```

## 1. Request destruction

For **rejected creation**, confirm `ApprovalRejected`, `Confirmed` and zero groups. Skip to [revoke access](#revoke). Preserve the PVC for separate review.

For an approved creation, confirm the group ID and VPC. Deleting a stack with `Retain` leaves the group in AWS. Request a destroy plan instead.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

[Review and approve the new plan]({{< relref "/docs/eks-labs" >}}#review) only if it removes the exact group. Return here after approval. If rejected, retain state and inspect the resource.

## 2. Confirm destruction before removing state

Require `Destroyed:Verified:Confirmed` and zero groups. If either check fails, keep the PVC and investigate. Record the volume name and reclaim policy.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.finishedAt}' --timeout=10m
RESULT=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.result}:{.status.execution.reason}:{.status.execution.closure}')
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
PV=$(kubectl -n "$ARGO_NS" get pvc iacstack-manual-sg-state -o jsonpath='{.spec.volumeName}')
test -n "$PV"
kubectl get pv "$PV"
```

Only after these checks, delete the stack and the verified lab's state. This permanently removes the PVC.

Save the evidence you need. Delete completed workflows by stack UID so their pods release the state volume.

```bash
test "$RESULT" = Destroyed:Verified:Confirmed
STACK_UID=$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl delete -f stack.yaml
kubectl -n "$ARGO_NS" delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n "$ARGO_NS" delete pvc iacstack-manual-sg-state --timeout=2m
kubectl get pv "$PV" --ignore-not-found
```

## 3. Revoke access {#revoke}

For rejected creation, delete only the rejected stack with `kubectl delete -f stack.yaml` after confirming the group is absent. Leave its state PVC intact. Then follow the common steps below.

Delete the template and runner permissions, then verify the role and association before removing them.

```bash
kubectl -n "$ARGO_NS" delete workflowtemplate iacstack-manual-aws-sg
kubectl delete -f "$LAB/quickstart-claim.yaml"
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f "$LAB/quickstart-runner.yaml"
```

Delete the inline policy and confirm the policy list is empty. Remove the temporary role and verify the association has disappeared.

```bash
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam list-role-policies --role-name "$ROLE_NAME" --query PolicyNames
aws iam delete-role --role-name "$ROLE_NAME"
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
```

## 4. Uninstall only the lab releases

```bash
helm uninstall iacstack-controller -n "$NS"
helm uninstall argo-workflows -n "$ARGO_NS"
kubectl -n "$ARGO_NS" get pvc
```

The original cluster, namespaces and CRDs remain. Check EBS for retained volumes, including temporary workspaces after failures. Storage can still incur charges. Never delete the namespace to bypass a state check. If setup stopped early, remove only recorded resources.

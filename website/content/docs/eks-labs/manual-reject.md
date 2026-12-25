---
title: Reject the EKS plan
description: Decline creation and verify that no group was created.
weight: 12
---

Use a fresh lab. Stop after [reading the plan]({{< relref "/docs/eks-labs" >}}#review) without approving. Keep the same terminal and reviewer identity. Check both IDs and reject once within an hour. If either ID changed, review again.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack reject "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## Verify rejected creation {#verify-rejection}

Return to the original operator. Require a confirmed rejection, the same stack UID and zero matching groups. If you rejected a destroy plan, stop here and keep the group and state.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.result.reason}'=ApprovalRejected --timeout=5m
kubectl iacstack status "$STACK" -n platform-system
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.closure}')" = Confirmed
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
```

Delete only the rejected stack. Keep its state PVC for separate review. Then [revoke lab access]({{< relref "/docs/eks-labs" >}}#revoke). EBS charges can continue.

```bash
kubectl delete -f stack.yaml
```

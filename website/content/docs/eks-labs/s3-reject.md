---
title: Advanced S3 lab – Reject the EKS plan
description: Decline creation and verify that no group was created.
weight: 32
---

Use a fresh lab. Stop after [reading the plan]({{< relref "/docs/eks-labs/s3" >}}#review) without approving. Keep the same terminal and reviewer identity. Replace `PLAN_ID` with the reviewed plan ID and reject once within an hour. If either ID changed, review again.

```bash
kubectl iacstack reject manual-approval-security-group -n platform-system --plan-id PLAN_ID
```

Wait for `ApprovalRejected`. Replace `VPC_ID` with the lab VPC ID and confirm that the group count is zero.

```bash
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status manual-approval-security-group -n platform-system
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)'
```

[Remove sandbox permissions]({{< relref "/docs/eks-labs/s3-cleanup" >}}). If you rejected a destroy plan, the group remains in AWS. Stop and check state before retrying.

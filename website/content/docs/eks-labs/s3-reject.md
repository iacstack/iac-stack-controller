---
title: Advanced S3 lab – Reject the EKS plan
description: Reject creation of the example bucket.
weight: 32
---

Use a fresh lab. Stop after [reading the plan]({{< relref "/docs/eks-labs/s3" >}}#review) without approving. Keep the same terminal and reviewer identity. Replace `PLAN_ID` with the reviewed plan ID and reject once within an hour. If either ID changed, review again.

```bash
kubectl iacstack reject bucket-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Wait for `ApprovalRejected` and confirm that no bucket matches your example name.

```bash
kubectl -n iacstack-quickstart wait iacstack/bucket-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl get iacstack bucket-stack -n iacstack-quickstart
kubectl get iacstack bucket-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
aws s3api list-buckets --query "length(Buckets[?Name=='$EXAMPLE_BUCKET'])"
```

[Remove sandbox permissions]({{< relref "/docs/eks-labs/s3-cleanup" >}}). If you rejected a destroy plan, the example bucket remains in AWS. Stop and check state before retrying.

---
title: "EKS · S3 state and drift"
description: "Argo Workflows · Tekton Pipelines"
weight: 20
---

Resume the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}#verified) in the same shell after creation and before cleanup. Both engines use the same key for the same stack identity.

## Inspect state on S3 {#tekton-state}

```bash
STACK_UID=$(kubectl -n iacstack-quickstart get iacstack bucket-stack -o jsonpath='{.metadata.uid}') &&
  test -n "$STACK_UID" &&
  STATE="states/iacstack-quickstart/bucket-stack/$STACK_UID/terraform.tfstate" &&
  aws s3api head-object --bucket "$STATE_BUCKET" --key "$STATE" \
    --expected-bucket-owner "$ACCOUNT_ID" --query '[VersionId,ServerSideEncryption]'
```

## Test tag repair {#tekton-drift-test}

Change only the example bucket’s `Purpose` tag as shown in [step 7]({{< relref "/docs/eks-labs/s3" >}}#verified). Preserve the state bucket and its locks. Expect only a tag repair in the review.

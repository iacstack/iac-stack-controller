---
title: "EKS · Estado e drift no S3"
description: "Argo Workflows · Tekton Pipelines"
weight: 20
---

Retome o [Quickstart EKS]({{< relref "/docs/eks-labs/s3" >}}#verified) no mesmo terminal, após a criação e antes da limpeza. Argo e Tekton usam a mesma chave para a mesma identidade de stack.

## Consulte o estado no S3 {#tekton-state}

```bash
STACK_UID=$(kubectl -n iacstack-quickstart get iacstack bucket-stack -o jsonpath='{.metadata.uid}') &&
  test -n "$STACK_UID" &&
  STATE="states/iacstack-quickstart/bucket-stack/$STACK_UID/terraform.tfstate" &&
  aws s3api head-object --bucket "$STATE_BUCKET" --key "$STATE" \
    --expected-bucket-owner "$ACCOUNT_ID" --query '[VersionId,ServerSideEncryption]'
```

## Teste a correção da tag {#tekton-drift-test}

Altere apenas a tag `Purpose` do bucket de exemplo conforme o [passo 7]({{< relref "/docs/eks-labs/s3" >}}#verified). Preserve o bucket de estado e os locks. A revisão deve propor apenas a restauração da tag.

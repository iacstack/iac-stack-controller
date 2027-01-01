---
title: Lab avançado com S3 – Rejeite o plano do EKS
description: Rejeite a criação do bucket de exemplo.
weight: 32
---

Use um laboratório novo. Pare após [ler o plano]({{< relref "/docs/eks-labs/s3" >}}#review), sem aprovar. Mantenha o mesmo terminal e a identidade do revisor. Substitua `PLAN_ID` pelo ID do plano revisado e rejeite uma vez em até uma hora. Se algum ID mudar, refaça a revisão.

```bash
kubectl iacstack reject bucket-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Aguarde `ApprovalRejected` e confirme que a contagem de buckets com o nome escolhido é zero.

```bash
kubectl -n iacstack-quickstart wait iacstack/bucket-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl get iacstack bucket-stack -n iacstack-quickstart
kubectl get iacstack bucket-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
aws s3api list-buckets --query "length(Buckets[?Name=='$EXAMPLE_BUCKET'])"
```

[Remova as permissões do sandbox]({{< relref "/docs/eks-labs/s3-cleanup" >}}). Se você rejeitou um plano de destruição, o bucket de exemplo permanece na AWS. Pare e confira o state antes de tentar novamente.

---
title: Lab avançado com S3 – Rejeite o plano do EKS
description: Recuse a criação e confirme a ausência do grupo.
weight: 32
---

Use um laboratório novo. Pare após [ler o plano]({{< relref "/docs/eks-labs/s3" >}}#review), sem aprovar. Mantenha o mesmo terminal e a identidade do revisor. Confira os dois IDs e rejeite uma vez em até uma hora. Se algum ID mudar, refaça a revisão.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack manual-approval-security-group -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack reject manual-approval-security-group -n platform-system --plan-id "$PLAN_ID"
```

Aguarde `ApprovalRejected`. Confirme que a contagem de grupos é zero.

```bash
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status manual-approval-security-group -n platform-system
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)'
```

[Remova as permissões do sandbox]({{< relref "/docs/eks-labs/s3-cleanup" >}}). Se você rejeitou um plano de destruição, o grupo permanece na AWS. Pare e confira o state antes de tentar novamente.

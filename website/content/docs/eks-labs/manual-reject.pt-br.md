---
title: Rejeite o plano do EKS
description: Recuse a criação e confirme a ausência do grupo.
weight: 12
---

Use um laboratório novo. Pare após [ler o plano]({{< relref "/docs/eks-labs" >}}#review), sem aprovar. Mantenha o mesmo terminal e a identidade do revisor. Confira os dois IDs e rejeite uma vez em até uma hora. Se algum ID mudar, refaça a revisão.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack reject "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## Confira a criação rejeitada {#verify-rejection}

Retome a identidade original do operador. Exija rejeição confirmada, o mesmo UID da stack e zero grupos correspondentes. Se você rejeitou uma destruição, pare e preserve o grupo e o state.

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

Apague apenas a stack rejeitada. Preserve o PVC de state para revisão separada. Depois [revogue os acessos do lab]({{< relref "/docs/eks-labs" >}}#revoke). Pode haver cobrança de EBS.

```bash
kubectl delete -f stack.yaml
```

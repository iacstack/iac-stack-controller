---
title: Rejeite um plano ou diagnostique o Kind
description: Confirme que a rejeição impede o apply e investigue uma execução parada.
weight: 12
---

Use a [prévia do Kind]({{< relref "/docs/getting-started/quickstart" >}}) no mesmo terminal. Aguarde o lançamento da v0.7.0 para executar o laboratório.

## Rejeite uma mudança pendente

Conclua a [revisão do plano]({{< relref "/docs/getting-started/quickstart" >}}#review). Pare **antes de aprovar**. Se já aprovou, use um novo laboratório para testar a rejeição. Confira os dois IDs e rejeite em até uma hora.

```bash
set -e
test "$(kubectl config current-context)" = kind-iacstack-manual
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack reject hello-stack -n platform-system --plan-id "$PLAN_ID"
```

Aguarde `ApprovalRejected`. Se rejeitou a criação, o último comando deve ficar sem saída. Se rejeitou uma alteração, confira se o valor anterior permanece.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

As duas decisões criam uma `IaCStackApproval` para um plano específico. Após a aprovação, o apply ainda exige autorização do controller e claim do runner. Após rejeitar, siga a [limpeza do Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup).

## Inspecione uma execução {#diagnostics}

Confira primeiro o contexto. Espere `kind-iacstack-manual`. Liste as stacks e confira os artefatos da execução atual.

```bash
kubectl config current-context
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack artifacts hello-stack -n platform-system
```

**Plano ausente ou ID diferente** — volte à [revisão]({{< relref "/docs/getting-started/quickstart" >}}#review) e leia o plano atual. Nunca reutilize uma decisão anterior. No Kind o texto está no Workflow. Você dispensa login no Argo.

**Pod pendente** — confira a StorageClass padrão. Espere um PVC persistente de 1 Gi chamado `iacstack-kind-state` e um temporário de 1 Gi para o workflow ativo. Preserve o volume de estado enquanto existir o recurso.

```bash
kubectl get storageclass
kubectl -n argo-workflows get pods,pvc
kubectl -n platform-system describe iacstack hello-stack
```

**Falha de claim** — verifique a identidade do runner e a permissão de criar claims. Espere `yes` com um administrador do laboratório autorizado a representar o runner.

```bash
kubectl -n platform-system get rolebinding iacstack-quickstart-claim
kubectl -n platform-system auth can-i create iacstackclaims.iacstack.io \
  --as=system:serviceaccount:argo-workflows:iacstack-quickstart
```

Mantenha os logs brutos privados. Para outros cenários, use laboratórios separados de [apply direto]({{< relref "/docs/kind-labs/direct-apply" >}}) ou [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}).

---
title: Rejeite um plano ou diagnostique o Kind
description: Confirme que a rejeição impede o apply e investigue uma execução parada.
weight: 12
---

Use o [quickstart do Kind]({{< relref "/docs/getting-started/quickstart" >}}) com Argo Workflows ou Tekton Pipelines. Os comandos abaixo usam a stack `web-stack` no namespace `iacstack-quickstart`.

## Rejeite uma mudança pendente

Conclua a [revisão do plano]({{< relref "/docs/getting-started/quickstart" >}}#review). Pare **antes de aprovar**. Se já aprovou, use um novo laboratório para testar a rejeição. Substitua `PLAN_ID` pelo ID do plano revisado e rejeite em até uma hora.

```bash
kubectl config current-context
```

Pare se o contexto não for o do teste.

```bash
kubectl iacstack reject web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Aguarde `ApprovalRejected`. Se rejeitou a criação, o último comando deve ficar sem saída. Se rejeitou uma alteração, confira se o valor anterior permanece.

```bash
kubectl -n iacstack-quickstart wait iacstack/web-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n iacstack-quickstart get iacstack web-stack -o jsonpath='{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get deployment iacstack-demo --ignore-not-found
```

As duas decisões criam uma `IaCStackApproval` para um plano específico. Após a aprovação, o apply ainda exige autorização do controller e claim do runner. Após rejeitar, siga a [limpeza do Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup).

## Inspecione uma execução {#diagnostics}

Confira primeiro o contexto. No Kind, espere `kind-iacstack-quickstart`. Em cluster existente, confira o contexto de teste escolhido. Liste as stacks e confira os artefatos da execução atual.

```bash
kubectl config current-context
kubectl iacstack list -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack steps web-stack -n iacstack-quickstart
kubectl iacstack artifacts web-stack -n iacstack-quickstart
```

**Plano ausente ou ID diferente** — volte à [revisão]({{< relref "/docs/getting-started/quickstart" >}}#review) e leia o plano atual. Nunca reutilize uma decisão anterior. O Argo salva o plano no Workflow e o Tekton em um Secret. Nos comandos de diagnóstico abaixo, troque `argo` por `tekton` se escolheu esse motor, inclusive na identidade da ServiceAccount.

**Pod pendente** — confira a StorageClass padrão. Espere um PVC persistente de 1 Gi chamado `iacstack-kind-state` e um temporário de 1 Gi para o workflow ativo. Preserve o volume de estado enquanto existir o recurso.

```bash
kubectl get storageclass
kubectl -n argo get pods,pvc
kubectl -n iacstack-quickstart describe iacstack web-stack
```

**Falha de claim** — verifique a identidade do runner e a permissão de criar claims. Espere `yes` com um administrador do laboratório autorizado a representar o runner.

```bash
kubectl get clusterrolebinding iacstack-quickstart-claim-argo
kubectl -n iacstack-quickstart auth can-i create iacstackclaims.iacstack.io \
  --as=system:serviceaccount:argo:iacstack-runner
```

Mantenha os logs brutos privados. Para outros cenários, use laboratórios separados de [aplicação direta]({{< relref "/docs/kind-labs/direct-apply" >}}) ou [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}).

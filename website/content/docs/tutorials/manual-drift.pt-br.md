---
title: Teste drift periódico com aprovação manual
description: Altere uma anotação no Kind e revise a correção do OpenTofu.
weight: 65
---

Para este exercício com OpenTofu, crie um Kind separado com `kind create cluster --name iacstack-manual --wait 2m` e escolha Argo no guia Kubernetes.

**v0.8.5** Continue no terminal do [lab Argo com Kind]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#verified) após verificar a criação. Para EKS, siga o teste de tag do [Argo]({{< relref "/docs/eks-labs/s3" >}}#cleanup) ou do [Tekton]({{< relref "/docs/getting-started/tekton-eks" >}}#verified).

## 1. Confirme seu laboratório {#baseline}

**Somente Kind** — espere `kind-iacstack-manual` e `Hello from Kind`.

```bash
CTX=kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl config current-context
kubectl --context "$CTX" -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

Confirme `Verified` e `Confirmed`. Anote o UID, a geração e a sequência da execução.

```bash
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack status "$STACK" -n "$NS"
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o custom-columns=UID:.metadata.uid,GEN:.metadata.generation,SEEN:.status.observedGeneration,HASH:.status.execution.intentHash
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o jsonpath='{.spec.reconciliation}{"\n"}{.status.capabilities}{"\n"}'
```

Exija `GEN` igual a `SEEN`, `managedApproval: true`, `reviewDigest: true` e `ControllerClaimV1`. A capacidade `check` desativada se refere a pedidos separados de leitura. Um `DriftCheck` agendado ainda pode executar o workflow completo com aprovação antes do apply.

## 2. Ative o intervalo e confira uma execução sem mudanças

Use dois minutos apenas neste laboratório. O intervalo conta a partir do último encerramento, então a checagem pode estar vencida. A alteração deve preservar o hash e evitar uma nova execução `GitOps`.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"2m"}}}'
kubectl iacstack status "$STACK" -n "$NS"
```

Aguarde a primeira execução agendada. Confira `DriftCheck`, `Interval` e `NoChanges` sem aprovação ou claim. Se aparecer outro gatilho, investigue antes de editar o recurso.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.trigger}'=DriftCheck --timeout=4m
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" \
  -o custom-columns=TRIGGER:.status.execution.trigger,SCHEDULE:.status.execution.triggerSchedule,RESULT:.status.execution.reason
```

## 3. Altere um campo fora da stack

Altere apenas a mensagem antes do próximo intervalo.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n iacstack-quickstart patch serviceaccount hello-stack \
  --type merge -p '{"metadata":{"annotations":{"message":"Drift lab"}}}'
```

## 4. Desative a agenda com a aprovação pendente

Aguarde um novo `DriftCheck`. Anote em privado a sequência, o UID do workflow, o ID do plano e o digest da prévia. Pare se o apply já começou ou outra operação está em espera.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=7m
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
```

Remova apenas o intervalo. Repita as leituras até `GEN` coincidir com `SEEN`. Espere a mesma execução pendente, o mesmo plano e digest. A mudança impede novos disparos e mantém a decisão em aberto.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null}}}'
kubectl -n "$NS" get iacstack "$STACK" -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 5. Decida e verifique

Confira as etapas e os logs do plano. Use o nome exato exibido por `steps`.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

Revise o novo plano antes de decidir. Respeite eventuais janelas de remediação. Após a aprovação, o apply ainda depende de autorização do controller e claim do runner.

**Kind** — repita a [revisão e decisão]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#review) apenas para restaurar a mensagem. Após o encerramento espere `Hello from Kind` se aprovar ou `Drift lab` se rejeitar.

```bash
kubectl --context kind-iacstack-manual -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

Repita `kubectl iacstack status "$STACK" -n "$NS"` após dois minutos. Confira se o agendamento parou. Depois que a execução terminar, remova apenas este cluster descartável com `kind delete cluster --name iacstack-manual`.

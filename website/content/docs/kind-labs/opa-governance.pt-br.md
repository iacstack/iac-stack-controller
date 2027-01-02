---
title: Decisões do OPA no Kind
archiveVersion: v0.8.5
weight: 30
---

**Laboratório histórico.** Mantenha as versões fixadas em conjunto. Para uma instalação nova, use o [Quickstart]({{< relref "/docs/getting-started" >}}).

Para este exercício com OpenTofu, crie um Kind separado com `kind create cluster --name iacstack-manual --wait 2m`.

**v0.8.5.** Comece em um lab novo e isolado. Os workflows usam o mesmo nome de stack e volume de state. Nunca troque o template de uma stack existente para fazer este exercício.

O runner baixa o módulo e a [política Rego](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/consumer/policies/policy.rego) no mesmo commit. Ele classifica o plano salvo e entrega ao OPA apenas a operação, o código de saída, a contagem de exclusões e o modo de risco. O usuário pode acrescentar um veto (`policy: deny`). Ele não pode solicitar aprovação automática. Decisão desconhecida ou erro de avaliação interrompe o workflow.

O template faz o checkout e confere a revisão, o vínculo do state e o digest do plano salvo antes de confirmar a autorização de apply. Um plano normal sem alterações retorna `NoChanges`.

## 1. Prepare o lab

Siga os passos 1 a 3 do [guia Helm]({{< relref "/docs/getting-started/helm" >}}).

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/opa-pvc.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-kind-opa-pvc
```

## 2. Envie a stack

Espere que `workflowRef.name` selecione `iacstack-kind-opa-pvc` pelo nome exato. Pare se o template não existir ou houver erro de permissão.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/opa-pvc-stack.yaml
```

A criação isolada de `hello-stack` com montagem automática de token desativada e mensagem `Hello from Kind` segue o caminho `AutoApply`.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step policy
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Espere `Verified` e `Hello from Kind false`.

## 3. Confira o bloqueio

Como operador, adicione um veto explícito. Até um plano vazio fica bloqueado. Exija `PolicyDenied` e confira que o recurso permanece igual.

```bash
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"inputs":{"policy":"deny"}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.result.reason}'=PolicyDenied --timeout=10m
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step policy
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

## 4. Revise uma alteração

Remova o veto e altere apenas a mensagem. Aguarde `Pending`. Revise o novo plano. Ele deve atualizar apenas a anotação.

```bash
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"inputs":{"policy":null,"message":"Reviewed in Kind"}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n "$NS"
```

Aprove somente após a revisão. Se discordar, [rejeite]({{< relref "/docs/getting-started/quickstart-review" >}}) com os mesmos IDs. A ServiceAccount existente deve manter a mensagem inicial.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Após a aprovação, espere `Reviewed in Kind false`.

## Limpeza

Depois que a execução terminar, remova apenas este cluster descartável com `kind delete cluster --name iacstack-manual`.

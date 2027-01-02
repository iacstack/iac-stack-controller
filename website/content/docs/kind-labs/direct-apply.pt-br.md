---
title: Aplicação direta no Kind
archiveVersion: v0.8.5
weight: 20
---

**Laboratório histórico.** Mantenha as versões fixadas em conjunto. Para uma instalação nova, use o [Quickstart]({{< relref "/docs/getting-started" >}}).

Para este exercício com OpenTofu, crie um Kind separado com `kind create cluster --name iacstack-manual --wait 2m`.

**v0.8.5.** Comece em um lab novo e isolado. Os workflows usam o mesmo nome de stack e volume de state. Nunca troque o template de uma stack existente para fazer este exercício.

O perfil de aplicação direta executa as mudanças planejadas **sem revisão humana**, inclusive a destruição. Use apenas se o workflow e todos os solicitantes autorizados puderem alterar o lab. Para exigir uma decisão humana, use o quickstart manual.

O template faz o checkout e confere a revisão, o vínculo do state e o digest do plano salvo antes de confirmar a autorização de apply. Um plano normal sem alterações retorna `NoChanges`.

## 1. Prepare o lab

Siga os passos 1 a 3 do [guia Helm]({{< relref "/docs/getting-started/helm" >}}).

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/direct-pvc.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-kind-direct-pvc
```

## 2. Envie a stack

Espere que `workflowRef.name` selecione `iacstack-kind-direct-pvc` pelo nome exato. Pare se o template não existir ou houver erro de permissão.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/direct-pvc-stack.yaml
```

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Espere `Verified` e `Hello from Kind false`.

## Limpeza

Depois que a execução terminar, remova apenas este cluster descartável com `kind delete cluster --name iacstack-manual`.

---
title: Apply direto no Kind
weight: 20
---

**Prévia da v0.7.0.** Aguarde a homologação e a publicação do plugin, do chart e do runner. Comece em um lab novo e isolado. Os workflows usam o mesmo nome de stack e volume de state. Nunca troque o template de uma stack existente para fazer este exercício.

Direct executa as mudanças planejadas **sem revisão humana**, inclusive a destruição. Use apenas se o workflow e todos os solicitantes autorizados puderem alterar o lab. Para exigir uma decisão humana, use o quickstart manual.

O template faz o checkout e confere a revisão, o vínculo do state e o digest do plano salvo antes de confirmar a autorização de apply. Um plano normal sem alterações retorna `NoChanges`.

## 1. Prepare o lab

Execute apenas os passos 1 e 2 do [quickstart Kind]({{< relref "/docs/getting-started/quickstart" >}}). Pare antes do pedido de ServiceAccount. Mantenha a sessão Bash aberta.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/a81684c54854cc1a0e35a4d24d3505401b4d302d/website/static/examples/kind-lab
kubectl apply -f "$LAB/direct-pvc.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-direct-pvc
```

## 2. Envie a stack

Espere que `workflowRef.name` selecione `iacstack-kind-direct-pvc` pelo nome exato. Pare se o template não existir ou houver erro de permissão.

```bash
kubectl create -f "$LAB/direct-pvc-stack.yaml"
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

Após o encerramento da execução, [apague apenas este cluster Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup). Apagar apenas a stack preserva a ServiceAccount e o volume de state.

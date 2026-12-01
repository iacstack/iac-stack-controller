---
title: Workflow de aplicação direta
weight: 10
---

Altere um input da stack de [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) e observe o mesmo workflow aplicar a nova intenção. O alias `direct` usa apply automático no laboratório.

![Workflow direto da validação até a verificação]({{< site-asset "diagrams/workflow-direct.pt-br.svg" >}})

## 1. Atualize a mensagem

Confirme que o contexto corresponde ao cluster isolado usado no quickstart (no Kind, `kind-iacstack-quickstart`). Atualize o campo `spec.inputs.message` da stack.

```bash
kubectl config current-context
kubectl -n platform-system patch iacstack hello-stack --type merge \
  -p '{"spec":{"inputs":{"message":"IaCStack reconciled"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

## 2. Confira a nova execução

Aguarde a nova tentativa terminar, encerre o watch e confira o valor atualizado.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

O ConfigMap deve mostrar `IaCStack reconciled`. Para experimentar um gate, siga para o [workflow de aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}}), ou para os [exemplos com a release]({{< relref "/docs/tutorials/consumer-examples" >}}), que reaproveitam este cluster sem builds locais.

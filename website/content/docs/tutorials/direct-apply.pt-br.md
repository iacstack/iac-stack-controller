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

O valor esperado é `IaCStack reconciled`. Para solicitar outro plano com o mesmo ConfigMap desejado, altere um input auxiliar. O quickstart lê apenas `message` dos inputs. A nova intenção gera outro plan e o resultado esperado é `NoChanges`.

```bash
kubectl -n platform-system patch iacstack hello-stack --type merge \
  -p '{"spec":{"inputs":{"review_run":"second-plan"}}}'
kubectl -n platform-system get iacstack hello-stack -w
```

Após a nova tentativa terminar, confira o resultado e o alvo.

```bash
kubectl -n platform-system get iacstack hello-stack -o json | jq '.status'
kubectl -n iacstack-quickstart get cm hello-stack -o jsonpath='{.data.message}'
```

## Exemplo no EKS

O laboratório EKS usou outro template com uma política OPA simplificada configurada para apply automático. O plano propôs um Security Group, o gate manual foi pulado e a EC2 confirmou a criação após o resultado `Verified`. A imagem mostra o plano antes do apply.

![Relatório do plano com um Security Group a criar]({{< site-asset "images/tutorials/direct-sg-plan.png" >}})

[Apply com aprovação]({{< relref "/docs/tutorials/manual-approval" >}}) · [Limpeza e propriedade do state]({{< relref "/docs/operations/helm-lifecycle" >}})

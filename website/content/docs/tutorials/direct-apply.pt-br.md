---
title: Workflow de aplicação direta
weight: 10
---

Execute um workflow automático no Kind descartável de [Primeiros passos]({{< relref "/docs/getting-started" >}}). O lab registra o alias `iacstack-independent` com a autorização do controller desabilitada. Cada tentativa resolve a revisão e o alvo, gera o plano, aplica as mudanças e verifica o resultado.

![Workflow direto da validação até a verificação]({{< site-asset "diagrams/workflow-direct.pt-br.svg" >}})

## 1. Inspecione a primeira execução

Após o cenário `independent` terminar, preserve o cluster e defina `KUBECONFIG` com o caminho impresso pelo harness. Compare o workflow e o ConfigMap atual.

```bash
kubectl -n platform-system get iacstack independent -o yaml
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=independent
kubectl -n e2e-target get configmap independent \
  -o jsonpath='{.data.network\.json}'
```

O harness faz uma atualização de input. Registre o valor observado antes de testar a próxima alteração.

## 2. Altere o estado desejado


```bash
kubectl -n platform-system patch iacstack independent --type=merge \
  -p '{"spec":{"inputs":{"cidr":"10.84.0.0/16"}}}'
kubectl -n platform-system get iacstack independent -w
```

Aguarde a nova execução terminar. Consulte novamente o ConfigMap e confirme o CIDR `10.84.0.0/16`. Essa integração direta publica o resultado sem claim ou aprovação humana.

## 3. Preserve ou remova o laboratório

Mantenha o cluster para o [workflow de aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}}). Quando terminar, siga a limpeza de [Primeiros passos]({{< relref "/docs/getting-started" >}}).

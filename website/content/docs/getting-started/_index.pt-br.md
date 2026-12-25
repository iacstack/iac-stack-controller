---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**Trilha recomendada:** [Quickstart com aprovação manual]({{< relref "/docs/getting-started/manual-quickstart" >}}). Esta página mantém o procedimento existente; não substitua o gate ou as versões sem homologação.


## Aprenda primeiro o ciclo de aprovação

O objetivo é entender como uma intenção vira uma mudança revisada: solicitar, planejar, revisar, aprovar ou rejeitar, aplicar e verificar. A aprovação humana não substitui o claim técnico.

### 1. Escolha o ambiente

| Ambiente | Preparação | Exercício de aprovação |
| --- | --- | --- |
| Kind, sem AWS | [Cluster local]({{< relref "/docs/getting-started/quickstart" >}}) | [Aprovação manual]({{< relref "/docs/getting-started/quickstart" >}}#review) |
| EKS de sandbox | [Preparação EKS]({{< relref "/docs/eks-labs" >}}) | [Aprovação manual EKS]({{< relref "/docs/eks-labs/manual-approval" >}}) |
| Kubernetes existente | [Instalação Helm]({{< relref "/docs/getting-started/helm" >}}) | [Configuração de aprovação]({{< relref "/docs/operations/approval" >}}) |

Os exemplos executáveis atuais ainda incluem bootstrap direto e gates legados. A trilha manual gerenciada como primeiro provisionamento depende de novos manifests homologados. Confira as versões e limitações de cada receita; não misture runners e controllers.

### 2. Acompanhe a execução

Use a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) para consultar status, steps e logs. Para aprovação gerenciada, revise o artefato exato e use o ID do plano. Para o gate legado, siga o procedimento específico da receita.

### 3. Explore outras capacidades

Depois de entender a aprovação, compare [Direct, OPA e drift]({{< relref "/docs/labs" >}}), [reconciliação periódica]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).

Para administrar a plataforma, consulte [identidade e RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [arquitetura]({{< relref "/docs/architecture" >}}) e [registro de workflows]({{< relref "/docs/tutorials/create-workflow" >}}).

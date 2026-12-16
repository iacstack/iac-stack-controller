---
title: Documentação
type: docs
weight: 1
---

O IaC Stack Controller acrescenta reconciliação ao Terraform e ao OpenTofu sem impor como planejar, aprovar ou aplicar. O Kubernetes guarda a intenção da stack, o controller coordena o ciclo de vida, e seu workflow no Argo roda a pipeline que você escolheu.

## Encontre seu ponto de partida

{{< reader-paths >}}

## Siga uma trilha

- **Primeira execução:** [Crie e atualize um ConfigMap no Kind]({{< relref "/docs/getting-started/quickstart" >}}). Depois, escolha aprovação, OPA ou drift no [catálogo de labs]({{< relref "/docs/labs" >}}).
- **Hora de customizar:** [Crie e registre seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}), [sincronize uma stack a partir do Git]({{< relref "/docs/tutorials/sync-from-git" >}}) ou [consulte os guias por tarefa]({{< relref "/docs/tutorials" >}}).
- **Avaliando adoção:** veja [o que o controller faz]({{< relref "/docs/what-is-iacstack" >}}), [quem cuida de cada componente]({{< relref "/docs/architecture" >}}) e [como os modelos de execução se comparam]({{< relref "/docs/concepts/choosing-a-controller" >}}). O projeto está em fase pré-1.0.

[Instale em um cluster existente]({{< relref "/docs/getting-started/helm" >}}) · [Referência da API e de execução]({{< relref "/docs/reference" >}})

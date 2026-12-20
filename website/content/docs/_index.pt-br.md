---
title: Documentação
type: docs
weight: 1
---

O IaC Stack dá ao time de plataforma um jeito consistente de pedir, aprovar e acompanhar mudanças de infraestrutura no Kubernetes. A stack declara o que você quer, o controller coordena a execução e o workflow no Argo executa com as ferramentas, credenciais e backend de state que você escolher.

## Encontre seu ponto de partida

{{< reader-paths >}}

## Siga uma trilha

- **Primeira execução:** [Crie seu primeiro ConfigMap no Kind]({{< relref "/docs/getting-started/quickstart" >}}). Depois, escolha aprovação, OPA ou drift no [catálogo de labs]({{< relref "/docs/labs" >}}).
- **Do Git ao GitOps:** [Sincronize uma IaCStack no Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}).
- **Mantenha sua pipeline:** [Adapte seu workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) e reaproveite seus módulos ou scripts.
- **Hora de customizar:** [Crie e registre seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}) ou [consulte os guias por tarefa]({{< relref "/docs/tutorials" >}}).
- **Avaliando adoção:** veja [o que o controller faz]({{< relref "/docs/what-is-iacstack" >}}), [quem cuida de cada componente]({{< relref "/docs/architecture" >}}) e [como os modelos de execução se comparam]({{< relref "/docs/concepts/choosing-a-controller" >}}). O projeto está em fase pré-1.0.

[Instale em um cluster existente]({{< relref "/docs/getting-started/helm" >}}) · [Referência da API e de execução]({{< relref "/docs/reference" >}})

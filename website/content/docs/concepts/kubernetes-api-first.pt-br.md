---
title: Por que usar Kubernetes para infraestrutura como código?
linkTitle: Por que Kubernetes?
description: Compare um job de CI com uma IaCStack persistente e veja o que continua sob responsabilidade da equipe.
keywords: ["por que Kubernetes"]
weight: 10
---

Na sexta, a pipeline aplicou uma mudança com Terraform. Hoje, alguém editou uma tag de EC2 no console da AWS. A última execução continua verde e o Argo CD pode mostrar o manifesto como sincronizado. Como a pessoa de plantão descobre a diferença?

Com uma `IaCStack`, a equipe consulta o mesmo recurso antes, durante e depois de cada execução. O Kubernetes guarda o pedido na `spec` e a última observação no `status`. O controller roda no cluster. O destino pode estar fora dele, como uma EC2 ou um bucket S3.

## O que muda para quem já usa CI?

| Dúvida | Job pontual de CI | Com IaC Stack |
| --- | --- | --- |
| O que o time pediu? | Localize a revisão e os parâmetros da execução relevante. | Consulte a fonte, os parâmetros e o workflow na Stack. |
| Como descobrir uma mudança posterior? | Agende uma comparação na CI e publique o resultado. | Na Stack em modo `Continuous`, defina um intervalo ou uma agenda cron. Um workflow compatível compara o destino e informa o drift. |
| Quem pode agir? | Configure permissões na pipeline e nos ambientes. | Use RBAC e políticas de admissão do Kubernetes para controlar pedidos. O workflow selecionado governa a mudança. |
| Onde a execução parou? | Localize o job e consulte seus logs. | Confira o status e a próxima ação na Stack. Siga a referência da execução até o workflow e os logs. |

É possível implementar esses controles na CI. O ganho para a plataforma é que `kubectl`, GitOps e um portal de autosserviço podem usar a mesma API para workflows diferentes. Mantenha os testes de pull requests na CI. [Avalie o custo operacional]({{< relref "/docs/tutorials/evaluating-adoption" >}}) antes de adicionar o controller e um motor de workflows.

## Como ler uma Stack

O exemplo pede três instâncias e uma checagem 24 horas após o fim da última execução. Para testar, registre o alias do workflow e forneça um repositório, uma revisão e parâmetros reais.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStack
metadata:
  name: app-compute
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/your-org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: governed
  inputs:
    instance_count: "3"
  reconciliation:
    driftCheckInterval: 24h
  lifecycle:
    deletionPolicy: Retain
```

O intervalo agenda a checagem. O [workflow e a política]({{< relref "/docs/operations/orchestration" >}}) determinam se o desvio será apenas informado, se haverá revisão ou se a tag será corrigida. Confira a última observação antes de agir. Com `Retain`, excluir a Stack preserva a infraestrutura.

## O que continua com o time?

A equipe opera o Argo Workflows ou o Tekton Pipelines e adapta as etapas ao [contrato de execução]({{< relref "/docs/tutorials/bring-your-own" >}}). O runner precisa de identidade própria no provedor. Terraform ou OpenTofu continua usando seu backend para state e locking. O controller coordena uma tentativa ativa por Stack. Mantenha um único escritor por chave de state, mesmo entre Stacks diferentes.

[Engenharia de plataforma]({{< relref "/docs/concepts/platform-engineering" >}}) · [Acompanhe uma execução]({{< relref "/docs/how-it-works" >}}) · [Teste no Kind]({{< relref "/docs/getting-started/quickstart" >}})

---
title: Documentação
type: docs
weight: 1
---

O IaC Stack é um controller open source para infraestrutura como código no Kubernetes. A pipeline pode terminar com sucesso hoje e o recurso mudar amanhã. Agende checagens para detectar essas mudanças, defina quem pode aprovar a correção e acompanhe o resultado no Kubernetes.

[O que é o IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) · [Por que Kubernetes?]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Stack ou Composition?]({{< relref "/docs/concepts" >}}) · [Compare os controllers]({{< relref "/docs/concepts/choosing-a-controller" >}})

## Rode a primeira stack

Uma **IaCStack** é um recurso do Kubernetes que reúne o que você pediu e o último resultado observado. Ela continua disponível entre execuções.

**[Publique uma página NGINX com Terraform no Kind]({{< relref "/docs/getting-started/quickstart" >}}).** Escolha Argo Workflows ou Tekton Pipelines. Revise e aprove o plano pela CLI. Aumente as réplicas de duas para cinco fora do Terraform, revise a correção proposta e confira a volta para duas.

[Prefere Tekton, Ansible, um cluster existente ou EKS? Compare os quickstarts.]({{< relref "/docs/getting-started" >}})

## Crie duas Stacks com um pedido

**[Sua primeira Composition no Kind]({{< relref "/docs/getting-started/composition-kind" >}}).** A plataforma oferece HTTP Echo e NGINX no catálogo. Você envia uma **IaCStackComposition** e o controller cria duas Stacks, cada uma com seu plano. Depois, muda as réplicas do NGINX de duas para cinco e confere a correção sem reexecutar o Echo.

[Leia os status da v0.9.2]({{< relref "/docs/reference/operator-cli#operational-status" >}}) · [Impacto de uma saída · guia histórico v0.9.0]({{< relref "/docs/platform-090/impact" >}}) · [Atualize da 0.9.0]({{< relref "/docs/operations/helm-lifecycle#upgrade-092" >}})

## Reaproveite suas automações

- [Gere e valide um workflow localmente]({{< relref "/docs/getting-started/generate" >}}) para Argo Workflows ou Tekton Pipelines.
- Integre [um módulo Terraform ou OpenTofu]({{< relref "/docs/tutorials/bring-your-own" >}}), [um playbook Ansible]({{< relref "/docs/tutorials/ansible" >}}) ou [um script de shell]({{< relref "/docs/tutorials/day2-scripts" >}}).
- [Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}) e [compare oito arquiteturas de referência]({{< relref "/docs/reference-architectures" >}}).

## Adicione controles conforme a necessidade

| Dúvida | Guia |
| --- | --- |
| Quem pode solicitar, aprovar e aplicar uma mudança? | [Governança e aprovação]({{< relref "/docs/operations/approval" >}}) · [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) |
| Como acompanho todas as Stacks? | [Observabilidade]({{< relref "/docs/operations/observability" >}}) · [Painel no Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}) |
| Qual etapa falhou ou precisa de aprovação? | [Status, etapas e logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) · [CLI de operação]({{< relref "/docs/reference/operator-cli" >}}) |
| O que mudou fora do workflow? | [Teste de drift no Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) |
| Quando uma correção periódica pode começar? | [Cron, intervalos e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) |
| Como solicito uma única operação? | [RunRequest]({{< relref "/docs/reference/run-requests" >}}) · [Exemplo prático]({{< relref "/docs/tutorials/manual-run-request" >}}) |
| Como um time pode pedir seu próprio ambiente? | [Autosserviço com Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) · [Lab · Backstage]({{< relref "/docs/labs/backstage" >}}) |

[Componentes]({{< relref "/docs/components" >}}) · [Arquitetura]({{< relref "/docs/architecture" >}}) · [API e contrato]({{< relref "/docs/reference" >}}) · [Atualizações via Helm]({{< relref "/docs/operations/helm-lifecycle" >}})

O [plugin do Backstage](https://github.com/iacstack/backstage-plugin-iacstack) e o [servidor MCP](https://github.com/iacstack/iacstack-mcp) são projetos independentes. Confira as versões compatíveis e as permissões de cada projeto antes de conectá-lo a um cluster.

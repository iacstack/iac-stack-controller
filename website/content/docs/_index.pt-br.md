---
title: Documentação
type: docs
weight: 1
---

[Conheça as duas extensões opcionais do Controller v0.9.0]({{< relref "/docs/platform-090" >}})

O IaC Stack é um plano de controle para infraestrutura como código no Kubernetes. Integre um workflow que você já usa ao contrato de execução e acompanhe cada mudança desde o pedido até a verificação do resultado.

## Rode a primeira stack

**[Publique uma página NGINX com Terraform no Kind]({{< relref "/docs/getting-started/quickstart" >}}).** Revise o plano no Argo Workflows, aprove pela CLI e abra a página no navegador. Depois, altere o número de réplicas de duas para cinco e aprove a correção do drift.

[Prefere Tekton, Ansible, um cluster existente ou EKS? Compare os quickstarts.]({{< relref "/docs/getting-started" >}})

## Reaproveite suas automações

- [Gere e valide um workflow localmente]({{< relref "/docs/getting-started/generate" >}}) para Argo Workflows ou Tekton Pipelines.
- Integre [um módulo Terraform ou OpenTofu]({{< relref "/docs/tutorials/bring-your-own" >}}), [um playbook Ansible]({{< relref "/docs/tutorials/ansible" >}}) ou [um script de shell]({{< relref "/docs/tutorials/day2-scripts" >}}).
- [Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}}) e [compare oito arquiteturas de referência]({{< relref "/docs/reference-architectures" >}}).

## Adicione controles conforme a necessidade

| Dúvida | Guia |
| --- | --- |
| Qual etapa falhou ou precisa de aprovação? | [Status, etapas e logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) · [CLI de operação]({{< relref "/docs/reference/operator-cli" >}}) |
| O que mudou fora do workflow? | [Teste de drift no Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [Painel no Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}) |
| Quando uma correção periódica pode começar? | [Cron, intervalos e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) |
| Como solicito uma única operação? | [RunRequest]({{< relref "/docs/reference/run-requests" >}}) · [Exemplo prático]({{< relref "/docs/tutorials/manual-run-request" >}}) |
| Como um time pode pedir seu próprio ambiente? | [Autosserviço com Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) · [Kind · Backstage]({{< relref "/docs/getting-started/backstage-kind" >}}) |

[Arquitetura]({{< relref "/docs/architecture" >}}) · [API e contrato]({{< relref "/docs/reference" >}}) · [Atualizações via Helm]({{< relref "/docs/operations/helm-lifecycle" >}})

O [plugin do Backstage](https://github.com/iacstack/backstage-plugin-iacstack) e o [servidor MCP](https://github.com/iacstack/iacstack-mcp) são projetos independentes. Confira as versões compatíveis e as permissões de cada projeto antes de conectá-lo a um cluster.

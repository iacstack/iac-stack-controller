---
title: Operações de Day 2
description: Use playbooks, scripts ou CLIs existentes para verificações agendadas e operações governadas sob demanda.
weight: 30
---

Nem toda tarefa de infraestrutura é uma mudança Terraform. A plataforma pode disponibilizar uma operação reutilizável para atualizar configurações, iniciar ou parar instâncias, manter agentes ou coletar um relatório somente para leitura. O workflow pode usar Ansible, scripts shell ou uma CLI existente, sem precisar de state do Terraform.

[![Operações de Day 2: uma IaCStack registrada recebe solicitações agendadas ou sob demanda, executa um workflow confiável e reporta o resultado observado.]({{< site-asset "media/reference-architectures/06-day2.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/06-day2.pt-br.svg" >}})

## Como a arquitetura funciona

1. A plataforma versiona a rotina, registra um WorkflowTemplate e seu alias, e declara a IaCStack descrevendo a operação e os alvos permitidos.
2. Escolha um gatilho com o ciclo de vida adequado. Stacks Continuous suportam verificações periódicas de reconciliação por intervalo ou cron. A partir da v0.5.0, uma stack OnDemand aguarda uma `IaCStackRunRequest` individual e explícita (pela CLI ou por um agendador externo). OnDemand não aceita agendas de drift contínuo.
3. O controller coordena a tentativa. O workflow resolve o alvo, valida escopo e estado atual, aplica política e aprovação quando exigidas, obtém a autorização e o claim vinculado à tentativa quando aplicáveis, e roda a rotina autorizada.
4. Verifique o efeito e publique o resultado pelo contrato de execução. Por exemplo, parar uma instância que já está parada pode resultar em `NoChanges`, enquanto uma parada bem-sucedida e verificada resulta em `Verified`. Para uma solicitação individual, consulte a fase e o motivo no status. Uma parada verificada pode resultar em fase `Succeeded` e motivo `Verified`, enquanto a stack volta a `Idle`. Esse registro se refere à parada daquela instância.

A integração registrada para solicitações individuais precisa habilitar autorização. Antes da alteração, vincule o claim ao UID observado do Workflow Argo.

## Exemplo de organização dos repositórios

| Repositório | Responsável e conteúdo |
| --- | --- |
| `operations-workflows` | Plataforma ou operações: rotinas, runners e verificações versionadas. |
| `platform-config` | Plataforma: aliases, identidades e mapeamento de alvos aprovados. |
| `payments-operations` | Squad: stacks de operações aprovadas, inputs-base e restrições de valores; declarações por ambiente e alterações de agenda revisadas. |

Versione a declaração durável no Git. Envie solicitações pontuais pela API Kubernetes; não edite a spec da stack para executar uma ação isolada.

## Trade-offs

- **Continuous** atende verificações recorrentes do estado desejado e correção de drift. Cron é um gatilho de reconciliação, não um agendador de scripts independente.
- **OnDemand** atende operações independentes e parametrizadas; aguarda em Idle, não executa por editar sua declaração e não monitora drift continuamente.
- Os dois exigem validação do alvo pelo workflow, identidade restrita e novas tentativas seguras. Ansible pode gerenciar configuração do sistema operacional; uma CLI da cloud pode ser mais natural para start/stop.

## Aprofunde-se

[Rotinas shell / CLI]({{< relref "/docs/tutorials/day2-scripts" >}}) · [Ansible]({{< relref "/docs/tutorials/ansible" >}}) · [Exemplo OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}) · [Gatilhos de reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [API de solicitações individuais]({{< relref "/docs/reference/run-requests" >}})

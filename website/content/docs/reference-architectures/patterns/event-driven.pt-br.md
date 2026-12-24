---
title: Event-Driven e OnDemand
description: Converta eventos externos em solicitações OnDemand autenticadas, deduplicadas e governadas.
weight: 50
---

Algumas automações de infraestrutura precisam reagir a uma mudança em vez de aguardar uma verificação periódica. Um webhook, um alerta, outra aplicação ou um transporte de eventos pode sinalizar uma operação autorizada, como instalar um agente de monitoramento em um host recém-disponível. O IaC Stack não assina a fonte de eventos nativamente: um adaptador externo transforma o evento em uma solicitação para a API Kubernetes.

[![Eventos externos ou alertas chegam a um adaptador autenticado, que cria uma IaCStackRunRequest para uma stack OnDemand declarada; o workflow valida a solicitação e verifica a operação.]({{< site-asset "media/reference-architectures/08-event-driven.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/08-event-driven.pt-br.svg" >}})

## Como a arquitetura funciona

1. A plataforma registra um workflow compatível com autorização habilitada e uma IaCStack OnDemand com inputs-base e `allowedOverrides` explícitos. A criação não executa a operação; aguarda uma solicitação.
2. Um adaptador confiável recebe o evento, autentica a origem, verifica o cadastro e o mapeamento autorizado do alvo e rejeita eventos desconhecidos ou duplicados. Seleciona uma stack aprovada, não um workflow, comando ou credencial arbitrários recebidos do evento.
3. O adaptador envia uma `IaCStackRunRequest` imutável e namespaced, com um nome estável derivado do evento e os dados atuais da stack: nome, UID, generation e anotação exata de revisão. Os overrides são strings restritas pelas regras declaradas. Use validação estrita dos campos. Se uma nova tentativa encontrar um registro existente, compare a spec imutável; só o nome não confirma inputs idênticos.
4. O controller valida e reserva a solicitação quando elegível. O workflow confiável valida novamente o alvo, aplica política e aprovação quando apropriadas, obtém a autorização técnica e o claim vinculado à tentativa antes da alteração, executa a operação, verifica o efeito e reporta o resultado. O status da solicitação reflete aquela tentativa; a próxima solicitação utiliza os inputs-base originais e seus próprios overrides permitidos.

Restrinja a identidade Kubernetes do adaptador à leitura da stack mapeada e à criação de solicitações no namespace. Ela também precisa ler a solicitação existente para comparar a spec em caso de duplicata. Reserve a aprovação e a execução dos workflows a identidades distintas.

## Exemplo de organização dos repositórios

| Repositório | Responsável e conteúdo |
| --- | --- |
| `event-integrations` | Integração: adaptador webhook, autenticação, mapeamento de eventos, deduplicação e política de entrega. |
| `operations-workflows` | Plataforma/operações: rotina aprovada, validação do alvo e verificação. |
| `payments-operations` | Squad: declarações OnDemand e inputs permitidos por ambiente, versionados. |

Os PRs governam declarações duráveis; os eventos criam registros distintos de execução. Mantenha deduplicação além da exclusão do registro Kubernetes no adaptador, se necessário. Nunca coloque credenciais em payloads ou overrides. O pedido pode expirar ou ser rejeitado antes de iniciar um workflow. Use uma operação idempotente para lidar com reentregas e novas tentativas.

## Trade-offs

- **Vantagem:** operações rastreadas individualmente para diferentes alvos, sem alterar a configuração desejada persistente.
- **Custo:** autenticação externa, entrega e novas tentativas, deduplicação, validação de cadastro e observabilidade continuam sendo responsabilidade da integração.
- **Quando simplificar:** se o evento apenas solicita nova verificação da intenção existente, use o slot de solicitação de reconciliação contínua, não uma solicitação OnDemand individual parametrizada.

## Aprofunde-se

[Contrato de solicitações individuais]({{< relref "/docs/reference/run-requests" >}}) · [Day 2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}) · [Gatilhos de reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [Segurança dos workflows]({{< relref "/docs/tutorials/secure-workflows" >}}) · [Observabilidade]({{< relref "/docs/operations/observability" >}})

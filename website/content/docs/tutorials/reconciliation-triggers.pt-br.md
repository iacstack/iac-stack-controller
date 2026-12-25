---
title: Agende e solicite reconciliações
linkTitle: Gatilhos de reconciliação
description: Configure reconciliação periódica ou solicite uma checagem pela API do Kubernetes.
weight: 62
---

O IaC Stack pode agendar checagens de uma intenção declarada ou aceitar uma solicitação externa. O controller decide quando acionar o workflow registrado; o workflow executa a checagem e segue suas regras de governança. Gatilho não é aprovação nem autorização para aplicar.

Use um cluster Kubernetes compatível com IaC Stack Controller, Argo Workflows e uma stack existente cujo workflow implemente a checagem desejada. Selecione o contexto e namespace autorizados da stack.

## 1. Escolha um agendamento

Em uma stack Continuous, configure uma agenda periódica no YAML existente. Por exemplo, para checar às 08h e às 18h, no horário de Brasília, de segunda a sexta-feira:

```yaml
spec:
  reconciliation:
    driftCheckSchedule:
      cron: "0 8,18 * * 1-5"
      timeZone: America/Sao_Paulo
```

Esse é um trecho da declaração da stack, não um manifesto completo. Escolha uma agenda de calendário ou um intervalo, por exemplo:

```yaml
spec:
  reconciliation:
    driftCheckInterval: 24h
```

Se a stack é gerenciada por GitOps, versione a mudança. O controller acompanha a agenda; a execução pode aguardar dependências, suspensão ou outra tentativa. Horários de calendário perdidos não são repostos. O workflow decide se reporta o drift, pede aprovação ou o corrige.

## 2. Solicite outra checagem pela API do Kubernetes

Para uma stack com recurso de solicitação já provisionado pela plataforma, peça uma checagem incrementando sua sequência. A plataforma cria o `IaCStackReconcileRequest` uma vez, no namespace e com o mesmo nome da stack, vinculado ao seu UID.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: network-uat
  namespace: platform-system
spec:
  stackUID: REPLACE_WITH_CURRENT_STACK_UID
  sequence: 0
```

A plataforma deve substituir o placeholder pelo UID real, criar o pedido uma vez e conceder à identidade solicitante apenas as permissões necessárias. Consulte o [contrato da API e RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

Para um recurso de solicitação existente com sequência 0, um cliente autorizado pode solicitar a checagem 1:

```bash
kubectl -n platform-system get iacstackreconcilerequest network-uat -o yaml
kubectl -n platform-system patch iacstackreconcilerequest network-uat \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl iacstack status network-uat -n platform-system
```

Use a próxima sequência do recurso real; produtores simultâneos precisam coordenar ou usar precondição de concorrência. Repita a mesma sequência ao tentar entregar novamente. O pedido registra intenção de checar, não sucesso; pedidos pendentes podem ser consolidados. Nunca exclua ou recrie esse recurso só para forçar outra execução.

## 3. Escolha o gatilho certo

| Necessidade | Use |
| --- | --- |
| Reconciliação contínua em intervalos regulares | driftCheckInterval |
| Horários agendados em um fuso | driftCheckSchedule |
| Checar a intenção já declarada após um evento externo | IaCStackReconcileRequest |
| Operação parametrizada, acompanhada individualmente | [OnDemand e pedidos individuais]({{< relref "/docs/tutorials/ondemand-day2" >}}) (v0.5.0) |

Uma integração externa recebe seu evento, autentica e autoriza a solicitação e chama a API do Kubernetes. O controller não é um barramento de eventos e não aceita payload do evento nem permissões extras no recurso de reconciliação. O pedido individual tem contrato separado; versão e pré-requisitos estão na [referência da API]({{< relref "/docs/reference/run-requests" >}}).

[Consulte o status da stack]({{< relref "/docs/operations/troubleshooting" >}}) · [Configure a governança]({{< relref "/docs/operations/approval" >}})

## Ressalvas operacionais observadas na v0.6.0

O gatilho agendado `DriftCheck` não implica execução somente leitura. Com `capabilities.check: false`, o workflow manual no EKS executou o pipeline de plan e aprovação. Alterar ou remover `driftCheckInterval` mudou o hash da intenção e iniciou outra execução GitOps; a remoção também cancelou uma tentativa em espera no laboratório observado. Trate mudanças de agenda como potencialmente disparadoras de execução até homologar uma correção. `execution.sequence` identifica execuções sucessivas, não a contagem de retries; consulte `execution.attempt` e `retryPolicy.maxRetries` separadamente.

---
title: Agende e solicite reconciliações
linkTitle: Gatilhos de reconciliação
description: Configure reconciliação periódica ou solicite uma checagem pela API do Kubernetes.
weight: 62
---

**v0.8.5 · Argo Workflows e Tekton Pipelines** Escolha o que dispara a execução e quando uma correção periódica pode começar. O gatilho não concede aprovação. Use uma stack de teste já verificada, com workflow autorizado e backend de state conhecido.

| Quero… | Escolha |
| --- | --- |
| Verificar 24 horas após o fim da última execução | `driftCheckInterval` |
| Verificar em horários locais fixos | `driftCheckSchedule` |
| Limitar o início das correções periódicas | [Janelas de correção](#windows) nos valores do Helm |
| Conferir a mesma intenção após um evento | [ReconcileRequest](#recheck) |
| Acompanhar uma operação com ou sem inputs temporários | [RunRequest](#run-once) |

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

Use cron de cinco campos e fuso IANA. Defina só uma agenda em `spec.reconciliation`. O modo `OnDemand` não aceita nenhuma das duas. Horários perdidos não são repostos. Com GitOps, altere a origem no Git. Uma mudança válida apenas no agendamento preserva a intenção atual. Confira a geração observada antes de interpretar o status.

O padrão `driftCheckMode: Reconcile` permite chegar ao apply. Para [só detectar]({{< relref "/docs/tutorials/read-only-drift" >}}), use `driftCheckMode: ReadOnly` com integração compatível e identidade de leitura separada. Isso vale para verificações periódicas. O provisionamento inicial e as mudanças explícitas continuam usando o workflow normal.

## 2. Limite o horário das correções periódicas {#windows}

**Configuração da plataforma.** Incorpore o trecho aos valores revisados do chart do controller, preservando o perfil do workflow. Atualize todas as réplicas com a mesma configuração. No Argo, habilite autorização e `contract.controllerClaim: true` para a integração com janelas. O Tekton já usa esse protocolo. Se aparecer `WindowHandshakeRequired`, corrija a integração antes de tentar novamente.

```yaml
driftRemediationWindows:
  - name: weekday-repair
    namespaces: [platform-system]
    kind: allow
    cron: "0 18 * * 1-5"
    duration: 2h
    timeZone: America/Sao_Paulo
  - name: friday-freeze
    namespaces: [platform-system]
    kind: deny
    cron: "0 19 * * 5"
    duration: 1h
    timeZone: America/Sao_Paulo
```

A checagem das 08h pode detectar drift com a janela fechada. De segunda a quinta, uma correção pode começar das 18h até antes das 20h. Na sexta, o `deny` reduz a janela para 18h até antes das 19h. As regras valem para stacks em `platform-system`. Sem `namespaces` a regra é global. Um `deny` aplicável sempre prevalece. Se houver `allow` global e por namespace, ambos precisam permitir o início.

Com a janela fechada, você pode ver `driftPending=true` e `WaitingForDriftRemediationWindow`. O controller pode recalcular o plano na próxima abertura ou checagem regular. Cada plano novo exige revisão própria. A janela cobre correções periódicas e suas retentativas. Ela não interrompe o apply após um claim aceito nem controla pedidos explícitos, mudanças na declaração ou destroy.

Troque o nome e o namespace pelos da sua stack. O campo `NEXT_WINDOW_UTC` aparece quando o controller consegue determinar a próxima abertura.

```bash
kubectl iacstack status network-uat -n platform-system
kubectl -n platform-system get iacstack network-uat -o json |
  jq '.status | {observedGeneration,driftPending,execution:(.execution |
    {trigger,origin,sequence,attempt,nextAllowedWindow,retryEligible,retryBlockedReason})}'
```

## 3. Solicite outra checagem pela API do Kubernetes {#recheck}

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

Com o Controller e as CRDs da [v0.9.1]({{< relref "/docs/reference/iacstack-api#beta" >}}), também é possível usar `iacstack.io/v1beta1`. Mantenha o vínculo com o UID da Stack e a sequência do pedido existente.

A plataforma deve substituir o placeholder pelo UID real, criar o pedido uma vez e conceder à identidade solicitante apenas as permissões necessárias. Consulte o [contrato da API e RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

Para um recurso de solicitação existente com sequência 0, um cliente autorizado pode solicitar a checagem 1:

```bash
kubectl -n platform-system get iacstackreconcilerequest network-uat -o yaml
kubectl -n platform-system patch iacstackreconcilerequest network-uat \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl iacstack status network-uat -n platform-system
```

Use a próxima sequência do recurso real; produtores simultâneos precisam coordenar ou usar precondição de concorrência. Repita a mesma sequência ao tentar entregar novamente. O pedido registra intenção de checar, não sucesso; pedidos pendentes podem ser consolidados. Nunca exclua ou recrie esse recurso só para forçar outra execução.

## 4. Solicite uma execução individual {#run-once}

Use uma stack `Continuous` ou `OnDemand` autorizada para pedidos individuais. O exemplo usa `hello-stack` do [lab OpenTofu com Argo]({{< relref "/docs/getting-started/helm" >}}#hello-stack). Execute depois da criação e antes da limpeza. O pedido pode iniciar um plano real.

```bash
REQUEST="check-$(date -u +%Y%m%d%H%M%S)"
kubectl iacstack run hello-stack -n platform-system --name "$REQUEST"
kubectl iacstack request "$REQUEST" -n platform-system
kubectl iacstack status hello-stack -n platform-system
```

Consulte o mesmo pedido até o encerramento. Sem alterações, espere `Succeeded / NoChanges`. Se o envio expirar, consulte esse nome antes de reenviar. Outro nome pode iniciar outra operação. Se houver mudança, confira o pedido e o UID da execução antes de aprovar. [Teste um input temporário]({{< relref "/docs/tutorials/manual-run-request" >}}) ou [compare texto e JSON]({{< relref "/docs/reference/run-requests" >}}#typed-replacements).

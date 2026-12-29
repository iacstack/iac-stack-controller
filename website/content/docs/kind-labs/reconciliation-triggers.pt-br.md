---
title: Gatilhos de reconciliação no Kind
description: Veja uma checagem agendada e solicite outra pela API do Kubernetes.
weight: 20
---

**Local · Sem AWS · Aplicação direta com Kind concluída** Reserve alguns minutos para observar a checagem agendada.

Comece pela [aplicação direta com Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}) e espere o ConfigMap `hello-stack` aparecer. Este lab usa o modo padrão Continuous e dispara o mesmo workflow direto de dois jeitos. Não precisa da CLI do IaC Stack para concluir.

## 1. Peça uma execução pela API

Use o cluster descartável do quickstart. O recurso de pedido pertence a uma stack identificada pelo UID. Crie o pedido uma vez, com sequência zero:

```bash
CTX=kind-iacstack-quickstart
NS=platform-system
STACK=hello-stack
STACK_UID=$(kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID" && kubectl --context "$CTX" -n "$NS" create -f - <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: $STACK
  namespace: $NS
spec:
  stackUID: $STACK_UID
  sequence: 0
EOF
```

Use a sequência `1` para o pedido que acabou de criar:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstackreconcilerequest "$STACK" \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -w \
  -o 'custom-columns=STACK:.metadata.name,ACEITO:.status.lastReconcileRequest.sequence,WORKFLOW:.status.execution.workflow'
```

Quando `ACEITO` chegar a `1`, o controller aceitou o pedido e associou um Workflow a ele. Isso não significa aprovação nem sucesso. Pare a monitoração com Ctrl+C. Se repetir com um pedido que já existe, leia a sequência e incremente uma vez; se a resposta da API se perder, repita a mesma sequência. Um receptor de webhook ou outra automação externa pode enviar o mesmo pedido com acesso restrito ao Kubernetes. O controller não escuta barramentos de eventos.

## 2. Observe uma checagem agendada

Espere o workflow solicitado terminar. Só para este lab, troque o intervalo por um cron a cada dois minutos:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null,"driftCheckSchedule":{"cron":"*/2 * * * *","timeZone":"Etc/UTC"}}}}'
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -w \
  -o 'custom-columns=STACK:.metadata.name,GATILHO:.status.execution.triggerSchedule,PREVISTO:.status.execution.scheduledFor'
```

A edição do spec pode disparar uma reconciliação normal. Aguarde uma linha posterior com `Cron` e o horário previsto. Se houver um workflow ativo, um horário pode ser pulado; não é um cronômetro exato. Pare a monitoração e retire o agendamento de teste:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckSchedule":null}}}'
```

O gatilho pede uma checagem. Ele não substitui autorização, aprovação nem a política do workflow. O [guia de diagnóstico]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) mostra como ler um pedido pendente ou aceito com o plugin opcional.

**Próximo passo:** [Reaproveite um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}).

Para o workflow candidato que aguarda operações individuais sem disparo automático por criação/edição/drift, siga [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). Seu [contrato RunRequest]({{< relref "/docs/reference/run-requests" >}}) imutável é separado do slot que pode agrupar incrementos neste lab.

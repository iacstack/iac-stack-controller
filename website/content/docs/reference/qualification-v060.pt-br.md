---
title: Checagens, retentativas e aprovação
slug: execution-controls
aliases: ["/pt-br/docs/reference/qualification-v060/"]
weight: 28
---

**v0.8.0** Confira a tentativa atual antes de escolher uma ação. Consulte [cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) para configurar horários e [ciclo do Helm]({{< relref "/docs/operations/helm-lifecycle" >}}) para migração.

## Comandos de operação

Escolha o comando adequado ao caso. Cada solicitação depende de autorização no Kubernetes. O retry exige falha elegível confirmada antes do claim e o UID da tentativa que falhou.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
```

Para uma checagem isolada de leitura, escolha um nome novo.

```sh
kubectl iacstack check consumer -n team --name inspect-42 -o json
kubectl get iacstackcheckrequest inspect-42 -n team -o json
```

Para uma mudança pendente, confira o plano.

```sh
kubectl iacstack steps consumer -n team
kubectl iacstack logs consumer -n team --step plan
kubectl iacstack plan consumer -n team
```

Só em caso de falha confirmada e elegível, defina `FAILED_UID` com o UID da execução que falhou antes de solicitar nova tentativa.

```sh
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

Confira execution.closure, retryEligible, retryBlockedReason e nextAllowedWindow. A ausência pode indicar indisponibilidade. Uma capacidade descreve o alias e não concede acesso. Check fixa o destino atual e exige integração isolada de leitura. Impact lista possíveis descendentes no namespace. Uma mudança verificada no digest de saídas não sensíveis pode solicitar uma checagem de um inscrito direto. A checagem não dispara apply em cascata.

## Horários, aprovação e retenção

A regra deny prevalece. A janela limita somente o início da remediação periódica de drift e seus retries. A detecção continua com aliases compatíveis. Um claim aceito protege o apply em curso quando a janela fecha. Pedidos explícitos e mudanças declarativas mantêm a própria governança. A decisão humana usa um IaCStackApproval. O CustomRun do Tekton espera sem pod de execução. Pode haver auxiliar de afinidade do PVC. Com reviewDigest habilitado, confira a prévia privada sanitizada antes de aprovar. O plano binário tem verificação independente. Uma prévia legada sem digest não fornece essa garantia.

Retenha execuções nativas e seus filhos, pedidos, decisões, logs, prévias e versões de state pelo período necessário à auditoria. A CLI não reconstrói objetos expirados. As novas métricas de monitoramento, motor, retry, abertura e checagens refletem o cache. Ausência de dados não significa resultado negativo.

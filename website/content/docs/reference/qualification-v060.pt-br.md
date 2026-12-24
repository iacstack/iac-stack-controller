---
title: v0.6.0
weight: 28
---

Teste a atualização em ambiente isolado. Confira os [digests publicados](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.6.0) antes da instalação. Argo continua como padrão. Tekton é experimental e exige adesão por alias, especificação de Pipeline fixada por digest e RBAC correspondente. Uma instalação só com Tekton dispensa Argo. Em modo misto, isole identidades e permissões. Alterar o alias de uma execução ativa pode invalidar o vínculo.

## Atualização a partir da v0.5.0

Identifique tentativas, aprovações, pedidos pendentes, execuções, planos e versões de state. Pause novas entradas e conclua as mutações em curso. Preserve namespace, UID da stack, alias, revisão e chave do backend. Confira os digests do chart e das imagens. Aplique os sete CRDs da mesma distribuição antes do upgrade Helm. O Helm não atualiza CRDs automaticamente. Mantenha os quatro existentes. Os novos são IaCStackClaim, IaCStackRetryRequest e IaCStackCheckRequest. Confira stack, recurso, linhagem do state e uma nova revisão antes de habilitar capacidades.

Considere rollback somente com a instalação ociosa e stacks legadas que nunca dependeram dos novos controles. Mantenha os CRDs e o state. A versão anterior não aplica janelas de remediação, claims, gates Tekton nem os novos pedidos. Se houver resultado incerto, pare e confira o estado externo. Nunca exclua um CRD para desfazer um upgrade.

## Comandos de operação

Escolha o comando adequado ao caso. Cada solicitação depende de autorização no Kubernetes. O retry exige falha elegível confirmada antes do claim e o UID da tentativa que falhou.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
kubectl iacstack check consumer -n team --name inspect-42 -o json
kubectl get iacstackcheckrequest inspect-42 -n team -o json
kubectl iacstack steps consumer -n team
kubectl iacstack logs consumer -n team --step plan
kubectl iacstack plan consumer -n team
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

Confira execution.closure, retryEligible, retryBlockedReason e nextAllowedWindow. A ausência pode indicar indisponibilidade. Uma capacidade descreve o alias e não concede acesso. Check fixa o destino atual e exige integração isolada de leitura. Impact lista possíveis descendentes no namespace. Uma mudança verificada no digest de saídas não sensíveis pode solicitar uma checagem de um inscrito direto. A checagem não dispara apply em cascata.

## Horários, aprovação e retenção

A regra deny prevalece. A janela limita somente o início da remediação periódica de drift e seus retries. A detecção continua com aliases compatíveis. Um claim aceito protege o apply em curso quando a janela fecha. Pedidos explícitos e mudanças declarativas mantêm a própria governança. A decisão humana usa um IaCStackApproval. O CustomRun do Tekton espera sem pod de execução. Pode haver auxiliar de afinidade do PVC. Com reviewDigest habilitado, confira a prévia privada sanitizada antes de aprovar. O plano binário tem verificação independente. Uma prévia legada sem digest não fornece essa garantia.

Retenha execuções nativas e seus filhos, pedidos, decisões, logs, prévias e versões de state pelo período necessário à auditoria. A CLI não reconstrói objetos expirados. As novas métricas de monitoramento, motor, retry, abertura e checagens refletem o cache. Ausência de dados não significa resultado negativo.

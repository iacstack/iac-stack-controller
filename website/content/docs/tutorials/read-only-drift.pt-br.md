---
title: Agendar detecção de drift somente leitura
description: Observe um alvo fixado periodicamente sem autorizar remediação.
weight: 66
---

**Prévia de desenvolvimento.** Use uma stack Continuous isolada e verificada, com perfil de checagem autorizado. O [laboratório de drift manual]({{< relref "/docs/tutorials/manual-drift" >}}) usa o workflow governado padrão e não instala o verificador.

## Confira os pré-requisitos

Atualize o CRD de IaCStack **e** todos os controllers antes de habilitar a opção. CRDs antigos podem descartar campos desconhecidos e controllers antigos podem interpretar o agendamento como reconciliação normal. Aguarde o encerramento de execuções periódicas antes de trocar de modo, especialmente em integrações sem protocolo de claim. Um apply com claim efetivado pode terminar.

```bash
kubectl config current-context
read -rp 'Namespace: ' NS
read -rp 'Stack: ' STACK
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq '{generation: .metadata.generation, observed: .status.observedGeneration,
       alias: .status.capabilities.alias, check: .status.capabilities.check,
       execution: (.status.execution | {sequence, workflowUID, result, closure}),
       receipt: .status.check, drift: .status.driftPending,
       lastCheck: .status.lastCheckTime, lastScheduled: .status.lastScheduledCheckTime}'
```

Exija geração atual, execução Ready com encerramento confirmado e `check: true`. A plataforma deve fornecer um verificador independente fixado por digest, com ServiceAccount dedicada, UID fixado, montagem automática de token desativada e sem credenciais de escrita externa. Restrinja admissão, acesso à rede e injeção de identidade. No Argo, use executor separado. A capacidade informa a configuração do perfil. Ela não comprova isolamento em execução nem concede acesso.

No Argo, o executor pode precisar de um Secret de token da própria ServiceAccount para publicar resultados. Mantenha esse token fora do verificador. O [exemplo isolado no Kind](https://github.com/iacstack/iac-stack-controller/tree/dev/adoption-dx/tests/e2e/adoption#scheduled-observation-after-the-local-opa-lab) mostra essa separação para um único recurso.

## Escolha o modo na declaração da stack

Incorpore este trecho à fonte de verdade autorizada. Preserve inputs, alias e política de retry. Para Cron, substitua o intervalo por `driftCheckSchedule: {cron: "0 * * * *", timeZone: UTC}`. OnDemand não aceita modo ou agendamento de drift.

```yaml
spec:
  reconciliation:
    mode: Continuous
    driftCheckMode: ReadOnly
    driftCheckInterval: 30m
```

Somente as ocorrências periódicas usam o fluxo isolado de `IaCStackCheckRequest`. Criação, alterações da infraestrutura desejada, reconciliação explícita, operações individuais e destruição preservam suas regras de autorização. Editar somente o intervalo ou o Cron não reserva Apply em uma definição atual já estabelecida. A observação pode ocorrer fora da janela de remediação. Ela não cria autorização, aprovação, claim ou retry mutável. Uma tentativa de drift mutável interrompida ou com falha exige recuperação explícita antes de retomar o agendamento.

## Verifique o recibo

Depois da ocorrência, repita a consulta inicial. Procure `status.check.trigger: DriftCheck`, horário agendado, nome e UID do pedido. A sequência da execução normal permanece igual. Com a identidade Kubernetes autorizada, consulte o mesmo UID.

```bash
REQUEST=$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.check.name}')
kubectl -n "$NS" get iacstackcheckrequest "${REQUEST:?Missing receipt}" -o json |
  jq '{uid: .metadata.uid, operation: .spec.operation, target: .spec.stackRef,
       phase: .status.phase, reason: .status.reason, closure: .status.closure}'
```

Somente `ChangesDetected` ou `NoChanges` atual e confirmado altera `driftPending`. Uma detecção positiva exige uma decisão separada e governada para remediar. Falha, obsolescência, ausência de evidência ou incompatibilidade não limpam um diagnóstico anterior. `lastScheduledCheckTime` controla a cadência, inclusive recusas. O campo não comprova sucesso.

Suspensão e dependências pendentes impedem novos disparos. Checagens explícitas têm prioridade. Fila ocupada, conflito de nome, falta de permissão e perfil incompatível geram bloqueio sem alternativa mutável. Cada nova ocorrência recebe outro recibo. A política de retry não repete a checagem isolada. Preserve recibos ativos e use a retenção da plataforma para os encerrados. Checagens manuais ou de dependência podem substituir a última checagem no status.

Para parar o agendamento, remova o intervalo ou o Cron e mantenha `ReadOnly`. Remover o modo mantendo o agendamento, ou definir `Reconcile`, reativa o workflow normal e pode autorizar mutações conforme a política. Aguarde o encerramento e desative o agendamento antes de reverter a versão.

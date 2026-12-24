# RFC-005 — Janelas de remediação de drift e retry manual

- **Status:** Implementação de desenvolvimento conjunta com a RFC-007. Homologação e publicação pendentes.
- **Baseline:** IaC Stack Controller v0.5.0.
- **Roadmap:** evolução de governança operacional do controller antes da estabilização; fornece contrato de retry também para RFC-004 e RFC-006, sem acoplar suas releases. Prioridade e release a definir.
- **Relacionados:** [contrato de execução](../iacstack-execution-contract.md), [gatilhos](../reconciliation-triggers.md), [RFC-001: Policy Gate](rfc-001-iac-policy-gate-integration.md), [RFC-002: observabilidade](rfc-002-observability-grafana.md), [RFC-003: OnDemand](rfc-003-ondemand-overrides.md), [RFC-004: Backstage](rfc-004-backstage-integration.md).

## Evidência de encerramento

A projeção aditiva `status.execution.closure` também aparece em `execution.closure` no JSON da CLI e em `status.closure` dos recibos individuais e de retry. Omitido é desconhecido no legado. `Active` identifica uma tentativa em acompanhamento. `Confirmed` exige encerramento observado e identidade nativa correspondente, inclusive quando o resultado é Blocked. `Unknown` indica perda de identidade, ExecutionMissing ou OutcomeUncertain. `NotStarted` identifica pedido recusado antes da tentativa. Um horário de encerramento de pedido administrativo não comprova encerramento de executor. `observationEndedAt` é o limite local da observação. Não converta esse instante em `finishedAt`.

```json
{"execution":{"closure":"Unknown","retryEligible":false,"retryBlockedReason":"OutcomeUncertain"}}
```

Preservam-se fases, códigos e o timestamp observado quando disponível. O status orienta a interface. Para agir, a identidade deve poder criar o pedido no namespace e o controller precisa confirmar o UID atual, snapshot, revisão, evento, ausência de claim e falha técnica observada novamente na reserva. Uma tentativa confirmada pode continuar inelegível. Não reabrir o RunRequest nem deduzir autorização de `nextAllowedWindow`. [Checagens de dependências](rfc-008-dependency-impact.md) não concedem remediação.

## Decisões da branch de desenvolvimento

O [contrato de desenvolvimento](rfc-005-007-development.md) e os [exemplos](../../examples/tekton/README.md) detalham a implementação. Esta seção prevalece sobre a sintaxe ilustrativa e as questões abertas abaixo. A matriz continua pendente.

A configuração de instalação `driftRemediationWindows` aceita até 32 regras Cron de cinco campos com duração de 1 minuto a 7 dias e fuso IANA. Dentro de cada escopo vale a união de allows. Entre global e namespace vale a interseção e qualquer deny prevalece. O intervalo é fechado no início e aberto no fim. Atualização por rollout coordenado com configuração idêntica e drenagem das integrações antigas. Configuração inválida impede iniciar o manager. Não há recarga dinâmica.

O agendamento persiste `origin` nas continuações. Somente drift periódico de Apply entra na janela. Retry legado sem proveniência suficiente recebe tratamento conservador. Com janela aplicável, Argo precisa de `contract.controllerClaim: true`, autorização e CLI atualizada. Tekton sempre usa esse protocolo. Sem essa capacidade a checagem afetada é bloqueada com `WindowHandshakeRequired`. A aprovação humana continua independente.

Quando há drift com janela fechada, o controller revoga a autorização, encerra a tentativa sem claim e mantém `driftPending` e `WaitingForDriftRemediationWindow`. Replaneja na abertura ou na próxima detecção regular, o que ocorrer primeiro. Uma revisão ou solicitação explícita mantém a própria origem. O grant dura no máximo um minuto, limitado pelo calendário e pela aprovação. O runner cria um `IaCStackClaim` imutável. Somente o controller pode aceitar seu UID por CAS no status da stack após revalidar a tentativa. A CLI confere UID, intenção e prazo novamente antes de devolver controle ao ato mutável. Não reutilizar uma resposta perdida. O fechamento não interrompe um apply com claim aceito. Sincronizar os relógios e executar o claim imediatamente antes da escrita. Não existe transação distribuída com o provedor.

### Projeção pública

Os três campos são opcionais em `status.execution` da IaCStack e em `execution` de `kubectl iacstack status STACK -n NS -o json`. Exemplos parciais de uma espera e de uma falha técnica elegível, respectivamente.

```json
{"reason":"WaitingForDriftRemediationWindow","driftPending":true,"execution":{"trigger":"DriftCheck","nextAllowedWindow":"2026-12-24T09:00:00Z","retryEligible":false,"retryBlockedReason":"NotTechnicalFailure"}}
```

```json
{"reason":"ExecutionFailed","execution":{"trigger":"RunRequest","retryEligible":true}}
```

- `nextAllowedWindow` registra o próximo início permitido demonstrável em UTC RFC3339. Ausente para origem explícita, fora da espera ou quando o cálculo não é conclusivo. A busca percorre até 64 transições, considera DST e sobreposição, e acorda na próxima borda conservadora se necessário. Esse horário não concede autorização.
- `retryEligible` reflete a última avaliação do controller. Ausente significa desconhecido, inclusive para controllers anteriores. `retryBlockedReason` explica o impedimento ou a indisponibilidade. `EvidenceUnavailable` não equivale a false. CLI e consumidores não reimplementam o predicado. A projeção não valida os privilégios do usuário.
- `ExecutionActive` pede acompanhamento. `Suspended` e razões de dependência exigem restaurar prontidão. `StaleAttempt` ou `IntegrationChanged` pedem conferir a revisão. `UnresolvedTarget` impede repetir código ou destino não comprovado. `ExecutionUnconfirmed`, `ClaimRecorded` e `OutcomeUncertain` exigem investigação. `RetryRequestExists` orienta consultar o pedido já registrado.

### Retry delegado

```sh
kubectl iacstack status receipt -n production -o json
kubectl iacstack retry receipt -n production --execution-uid "$FAILED_UID" -o json
kubectl get iacstackretryrequests -n production
```

O comando simples `kubectl iacstack retry receipt -n production` captura o UID observado. Automações devem fixá-lo. A API namespaced `IaCStackRetryRequest` usa nome determinístico `retry-<workflow>`, referência exata de stack, origem, sequência, tentativa, UID nativo, hash da intenção, hash do snapshot e UID do RunRequest quando houver. Repetição de transporte consulta o mesmo nome e exige spec idêntica. O aceite é uma reserva, não sucesso da operação. Pedido ainda não reservado vence após 24 horas.

O mesmo agendador verifica a evidência de falha técnica terminal antes do claim, definição e alvo congelados, revisão, suspensão, dependências e integração. Incrementa sequência e tentativa, sem reiniciar o orçamento automático. Reavalia política, plano, aprovação e claim. O RunRequest terminal continua intacto. RBAC mínimo por namespace exige get de stacks e create/get do pedido. Aplicar admissão para delimitar alvos dentro do namespace. Clientes não possuem patch de stack, status ou executor. A anotação de recuperação administrativa permanece restrita. Evidência insuficiente ou resultado incerto não habilitam retry delegado. A retenção e as quotas são operadas pela plataforma.

## 1. Problema e objetivo — janelas de drift

Times de plataforma precisam decidir quando uma divergência detectada automaticamente pode ser corrigida. Por exemplo, um desvio em produção detectado às 14h deve ser visível imediatamente, mas sua remediação automática pode aguardar uma janela entre 22h e 02h ou um congelamento de fechamento contábil. Hoje o agendamento de drift define quando verificar; suspendê-lo perderia a visibilidade durante o congelamento.

A proposta é oferecer janelas opt-in **exclusivamente para autorizar remediação no ciclo periódico de drift** (intervalo/Cron) de stacks Continuous. Detecção e observação continuam fora da janela. O controller permanece agnóstico ao motor de execução.

**Decisão de escopo:** não é uma janela geral de apply, implantação ou ação operacional. A criação de uma stack, a alteração declarativa da intenção, pedidos explicitamente acionados pela API/CLI e operações OnDemand seguem a governança vigente, independentemente dessa janela. Mudanças humanas planejadas não ficam retidas por um calendário cujo propósito é limitar as correções automáticas de drift.

## 2. Escopo por tipo de execução

| Origem da execução | Comportamento |
| --- | --- |
| Criação da IaCStack | Fluxo normal, incluindo apply inicial, dentro ou fora da janela. |
| Alteração declarativa da intenção (por exemplo GitOps) | Fluxo normal, incluindo apply de nova versão/inputs, dentro ou fora da janela. |
| Checagem periódica de drift por intervalo/Cron | Detecta e reporta drift a qualquer hora; só inicia a remediação mutável na janela permitida, mantendo gate e aprovação existentes. |
| ReconcileRequest explícito e RunRequest/OnDemand | Fluxo normal da sua origem; um pedido não é automaticamente a remediação periódica e não herda sua espera. |
| Destruição/lifecycle explícito | Contrato vigente; não sujeito a janela de drift. |
| Retry | Herda o tipo e identidade da tentativa original; retry de drift não vira apply explícito para escapar da janela. |
| Stack sem política de janela | Comportamento atual preservado; nenhuma migração obrigatória. |

O controller identifica a origem por metadados confiáveis de agendamento e snapshot da tentativa, não por label ou parâmetro livre do solicitante. Não confundir a categoria de execução com uma etapa Terraform chamada apply. Cron de verificação de drift continua separado do calendário de remediação. Revisões novas da intenção não devem ser retidas por uma espera pendente de drift; respeitar o cancelamento/claim e a exclusividade já existentes.

## 3. Responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| Time de plataforma / API Kubernetes | Administrar política temporal versionada, com escopo e permissões definidos. |
| IaC Stack Controller | Identificar tentativa de drift periódico, resolver política efetiva, calcular janela, impedir autorização de remediação quando fechada, reagendar/reavaliar e publicar reason. |
| Workflow registrado / runner | Detectar e reportar drift, separar checks sem mutação de remediação, solicitar autorização antes da escrita, verificar grant/claim e executar/confirmar resultado. |
| IaC Policy Gate / aprovação humana | Decidir política e aprovação da mudança específica; janela aberta não substitui os controles. |
| Grafana / Backstage / CLI | Mostrar drift, motivo de espera, próxima janela e evidência. Nenhuma interface concede bypass da governança. |

A garantia se restringe aos workflows confiáveis que cumprem o contrato; não impede um operador autorizado a executar outra mudança explícita nem limita outros sistemas externos. A janela não equivale a freeze global da cloud ou a controle de Change Management.

## 4. Modelo proposto

Configuração opcional da plataforma no controller, disponível nesta branch. Priorizar regras globais e por namespace; avaliar escopo de stacks somente quando necessário. Seletores não podem ser manipulados para alterar a classificação de uma tentativa de drift. Regras obrigatórias não são sobrescritas por runtimeOverrides, alias ou alteração livre da spec.

```yaml
# Exemplo proposto: somente remediação periódica de drift.
driftRemediationWindows:
  - name: production-maintenance
    namespaces: [cartoes-prd]
    kind: allow
    cron: "0 22 * * *"
    duration: 4h
    timeZone: America/Sao_Paulo
  - name: monthly-close
    namespaces: [cartoes-prd]
    kind: deny
    cron: "0 0 1 * *"
    duration: 24h
    timeZone: America/Sao_Paulo
```

- Sem regra aplicável: comportamento atual. Com allow: remediação só dentro de janela permitida, respeitando todos os escopos obrigatórios. Deny aplicável prevalece sobre allow. Opcionalmente, contemplar freeze pontual com início/fim UTC, limitado à remediação de drift.
- Intervalos meio-abertos: início inclusivo e fim exclusivo. Cron de cinco campos, duração positiva limitada e timezone IANA explícito. Tratar meia-noite, sobreposição, DST, reinício e timestamps UTC.
- Configuração inválida deve ser rejeitada antes da aplicação. Quando não puder estabelecer uma política aplicável válida, bloquear remediação periódica afetada, com diagnóstico. Não bloquear criação/alteração explícita ou OnDemand por essa política.
- Definir inicialmente o modelo sem novo CRD se configuração global atender ao versionamento e distribuição consistente entre réplicas. Formato definitivo e atualização dinâmica a fechar no desenho.

## 5. Fluxo de execução

```text
Intervalo / cron de drift
  -> check / plan
  -> sem drift: NoChanges
  -> drift: reportar divergência; política + eventual aprovação
  -> autorização técnica: janela de remediação aberta?
      não: aguardar, drift permanece visível
      sim: grant válido + claim + remediação + verify
```

- Autorização/claim seguem o contrato atual. A evolução proposta adiciona a condição temporal somente à tentativa de remediação periódica. Avaliar antes do grant, no claim e imediatamente antes de iniciar a remediação, vinculando grant/validade à identidade da tentativa, plano, política e intenção observada. Fechar corrida de janela/claim mediante relógio confiável, prazo, precondições e revisão do mecanismo de claim/admissão; se não for possível comprovar elegibilidade, não iniciar a remediação.
- Checagens sem mutação e resultado NoChanges continuam fora da janela. Drift reportado segue pendente até verificação; janela fechada não é falha nem ausência de drift.
- Durante a espera, nova revisão da intenção segue regras existentes de cancelamento/claim; o novo apply explícito tem sua classificação própria. Se claim já aceito e operação efetivamente iniciada, acompanhar a conclusão e verificação com segurança ainda que a janela feche; não matar apply ativo, não reutilizar grant em outra tentativa. A janela controla início de correção, não duração garantida.
- Planos/aprovações podem expirar enquanto esperam; evitar retenção indefinida de locks. Replanejar/verificar e obter nova revisão quando exigida, preservando a identidade da intenção. Definir espera limitada ou término sem remediação com reagendamento no calendário, sem consumir retries por espera normal.
- Uma integração sem `contract.authorization` não oferece a fronteira de mutação necessária. Para stacks com janela obrigatória de drift, a checagem fora da janela precisa de workflow compatível que preserve o contrato; se não houver garantia de execução somente leitura, impedir a tentativa periódica afetada, sinalizando incompatibilidade. Não alterar as outras origens de execução desse workflow ou stacks sem janela.
- Suspend, dependências, deny de política, rejeição, intenção obsoleta e ausência de autorização continuam valendo. Abrir janela não substitui qualquer gate. Evitar requeue excessivo e corrida de réplicas.

## 6. Observabilidade e evidência

Proposta de reason `WaitingForDriftRemediationWindow` (nome/schema finais após refinamento), separado de WaitingApproval, Failed e Suspended. A CLI deve mostrar drift detectado, razão da espera, política aplicada, próxima abertura UTC/local quando calculável e tentativa associada. Não mostrar sucesso ou conclusão da correção sem evidência.

Prometheus/Grafana: gauge de stacks aguardando janela de remediação e contadores de esperas com cardinalidade controlada; drilldown e alertas opcionais de drift persistente. Backstage poderá apresentar esse motivo no stack detail e fleet. Registrar evidência da classificação periódica, política/revisão temporal e grant/claim, sem segredo ou state. Documentação EN/PT-BR com exemplo de produção em Kubernetes genérico e sem prometer qualificação ainda não executada.

## 7. Plano de implementação e homologação

1. Refinar classificação confiável de trigger, schema/configuração, relógio, precedência, atualização dinâmica, semântica de grant/claim e compatibilidade aditiva.
2. Implementar avaliação determinística, espera/requeue, integração à autorização de drift, status/métricas; adaptar workflows confiáveis sem introduzir linguagem de execução.
3. Criar padrão didático Terraform/OpenTofu e exemplo de drift de configuração (Ansible) no Labs, mantendo o contrato agnóstico.
4. Qualificar cenários de isolamento temporal e regressão das outras origens. Determinar release após evidência.

| ID | Cenário de aceite |
| --- | --- |
| W01 | Stack sem janela preserva comportamento v0.5.0, inclusive upgrade. |
| W02 | Checagem periódica fora da janela detecta e reporta drift sem remediar; NoChanges continua válido. |
| W03 | Allow/deny sobrepostos, janela cruzando meia-noite, IANA/DST, bordas, freeze pontual e próxima abertura. |
| W04 | Dentro da janela, drift passa por política/aprovação e remedeia; Deny/rejeição nunca aplica. |
| W05 | Fechamento ou política alterada entre grant/claim/escrita impede início de remediação; corrida, failover e duas réplicas. |
| W06 | Remediação comprovadamente iniciada antes do fechamento conclui/verifica com segurança; sem reutilização de grant. |
| W07 | Plano/approval expira durante espera, replanejar/revisar sem manter state lock indefinido; retry de drift continua sujeito à janela. |
| W08 | Criação e atualização declarativa executam o fluxo normal fora da janela, inclusive nova revisão enquanto drift aguarda (sem duplicar operação). |
| W09 | RunRequest/OnDemand, pedido explícito de reconciliação, destroy explícito e lifecycle continuam governados pelo contrato atual, sem depender da janela. |
| W10 | Suspensão/dependências preservadas; CLI/Grafana distinguem espera de remediação de falha/aprovação; nenhum vazamento de evidência. |
| W11 | Política inválida/indisponível e workflow sem autorização não liberam remediação periódica insegura; ausência de janela mantém legado. |
| W12 | Terraform/OpenTofu e Ansible com workflow de drift compatível: mesmo controle temporal agnóstico, sem alteração da intenção/base ou state. |

A aprovação da RFC não significa aceite desses cenários. A implementação precisa comprovar que nenhuma das origens explícitas foi bloqueada indevidamente e que remediação periódica não começa fora da janela.

## 8. Fora do escopo das janelas

- Controle temporal geral de provisionamento/deploy/apply, operações OnDemand, pedidos explícitos e destruição.
- Aprovação CAB/ServiceNow, calendário empresarial, break-glass automático ou autorização extraordinária.
- Interrupção forçada/rollback de remediação ativa ou garantia de conclusão até o fim da janela.
- Novo executor, state manager, engine de política ou linguagem de workflows.

## 9. Retry manual seguro e delegável

### 9.1 Contexto e objetivo

O retry automático por `spec.reconciliation.retryPolicy` já existe, incluindo backoff e limite. O código v0.5.0 também contém um mecanismo administrativo manual: a anotação `iacstack.io/retry-execution` vinculada ao nome do Workflow corrente dispara `ManualRetry` no reconciliador quando aplicável, inclusive caminho de recuperação de ExecutionMissing que exige confirmação administrativa do encerramento anterior. Há testes do comportamento legado em [reconciler_test.go](../../internal/controller/reconciler_test.go).

Não criar um segundo scheduler nem confundir retry com uma nova intenção: a evolução é **formalizar um contrato público e delegável**, com comando CLI oficial e integração aos clientes (Backstage/MCP), reutilizando o caminho de retry existente com precondições mais fortes. Sem exigir patch de YAML/metadata da IaCStack por cliente operacional; GitOps continua fonte de verdade. Preservar a compatibilidade do mecanismo administrativo legado, explicar sua diferença e revisar como ele fica protegido no escopo de remediação de drift.

### 9.2 Experiência planejada

Exemplo disponível nesta branch

```bash
kubectl iacstack status ec2-api -n cartoes-prd
kubectl iacstack retry ec2-api -n cartoes-prd
```

O comando consulta a tentativa elegível corrente e captura a identidade exata antes de submeter. Exibir namespace, nome, motivo de falha, revisão e tentativa, com erro acionável se a identidade mudou. Disponibilizar modo JSON para automação, referência explícita de tentativa quando a CLI for utilizada em integração e mecanismo de idempotência para repetição de transporte; sintaxe/flags definitivas após design. Retorno de aceite significa pedido registrado, não infraestrutura corrigida. Acompanhamento por status/request e código de saída compatível com os contratos existentes. Demonstrar um erro transitório (por exemplo falha de rede antes de mutação), correção da causa e retry seguro.

A RFC-004 e a RFC-006 reutilizam o mesmo contrato público, permissões e precondições. Não criar caminhos especiais de retry no Backstage ou no MCP. O MCP requer confirmação contextual e autorização efetiva para submeter o pedido, conforme sua RFC.

### 9.3 Contrato e classificação

- Definir uma solicitação dedicada de retry, imutável e escopada por namespace, com nome/chave idempotente, stack UID/generation/revisão, identidade da execução anterior (sequence, attempt, Workflow UID quando disponível, intent hash e tipo de trigger), vínculo ao pedido individual original se houver, razão opcional não confiável como identidade. Avaliar extensão segura da API de pedidos existente versus recurso aditivo específico; não sobrecarregar semântica do slot coalescente de reconciliação ou do RunRequest com payload diferente.
- Retry nunca muda origem, intenção, inputs, parâmetros efetivos do OnDemand, identidade do backend/destino, código pinado ou workflow registrado da tentativa anterior. Replanejar/revalidar revisão e evidência conforme contrato, gerando uma tentativa distinta com autorização/claim novos; nunca herdar aprovação, plano expirado ou grant anterior. Se definição ou alvo mudou, não reaplicar a intenção velha: declarar conflito e orientar nova solicitação normal.
- O retry de uma tentativa de drift periódico continua de origem periódica e sujeito à janela de remediação desta RFC, inclusive quando pedido manualmente. Retry de criação, atualização, RunRequest ou reconciliação explícita continua sujeito à semântica original, sem nova janela de mudança. Não deduzir origem a partir apenas do nome `ManualRetry`; preservar proveniência confiável no snapshot.
- Reaproveitar exclusividade e CAS do reconciliador, mesmo se duas réplicas ou dois clientes solicitarem o mesmo retry. Uma única reserva lógica por identidade elegível; nova tentativa deve ter identificador próprio e ligação causal com a falha. Não avançar com executor ativo ou resultado incerto. Não reabrir registros terminais de RunRequest (garantia v0.5.0); para retry de pedido individual encerrado, projetar um registro de retry vinculado ao original preservando o histórico, sem alterar seus inputs, terminal ou idempotência.
- Elegibilidade inicial: erro técnico com resultado terminal conhecido, executor anterior encerrado e contexto verificável, sem tentativa ativa, após revalidar elegibilidade, dependências, suspensão, target e risco de repetição. Rejeição de política, aprovação humana negada/expirada, estado de sucesso, intenção obsoleta ou resultado de execução desconhecido não são motivos para liberar retry delegado automaticamente. Reavaliar política/aprovação em nova tentativa elegível, não aproveitar decisão antiga como autorização.
- Se já houve claim ou escrita e o efeito é desconhecido, manter bloqueado para recuperação administrativa e verificação do estado real; não repetir operação não idempotente. Mesmo com resultado conhecido após escrita parcial, somente retry quando workflow comprovar estratégia de recuperação/idempotência e a segurança da operação. Não fazer force-unlock, cancelar workflow ativo ou remover finalizer para liberar retry. O retry não promete exatamente uma execução de efeito externo.
- Retry automático e manual compartilham mecanismo de exclusividade e política de recuperação. Um retry manual explícito pode iniciar nova tentativa após orçamento técnico automático esgotado, se elegível; não resetar ciclos indefinidamente nem confundir janela de espera com falha. Definir competição com retry automático e requests pendentes, retenção/limites e regras de consumo de uma solicitação.

### 9.4 Identidade, status e evidência

Acesso operacional mínimo: leitura da stack/tentativa e ação de retry específica, com autorização efetiva de target e segregação por namespace. Não conceder patch genérico de IaCStack, status, workflow, Secrets, state ou credenciais cloud. Caso recurso de pedido seja criado via API, RBAC create não limita referência interna para stack específica; usar namespace adequado ou admissão/integração de autorização confiável. O controller valida novamente identidade do alvo e precondições de execução; identidade do ator vem do mecanismo autenticado/auditoria, não de campo livre.

Registrar status do pedido (recebido, aceito/em espera, rejeitado/conflito, execução vinculada e resultado quando conhecido), referência à falha original, revisão, gatilho original, reason e timestamps. Mostrar na CLI/Backstage/MCP; métrica de retries com origem/resultado agregados, sem UIDs/tokens/segredos como labels. A ausência de evidência não vira sucesso. Retenção bounded e distinção de resultado conhecido/incerto; preservar status original de solicitação encerrada.

### 9.5 Implementação e homologação do retry

Definir schema e evidência de contrato antes do código; inventariar mecanismo da anotação e testes atuais. Reutilizar caminho seguro de ManualRetry/admissão/retry, evoluir APIs, CLI e RBAC apenas quando necessário; manter compatibilidade e documentar exemplos simples. Homologar separadamente no Labs, com Terraform/OpenTofu e operação individual idempotente. Nenhuma implementação é autorizada apenas por este documento.

| ID | Cenário de aceite |
| --- | --- |
| R01 | Falha técnica antes da mutação, retries automáticos esgotados; CLI solicita retry elegível, observação/resultado corretos, identidade nova e intenção preservada. |
| R02 | Pedido repetido, resposta perdida, corrida de dois usuários/controllers e retry automático simultâneo; não duplicar reserva/mutação. |
| R03 | Stack suspensa, dependência não pronta, tentativa/UID/revisão stale, stack recriada ou execução em andamento; negar/esperar conforme contrato, sem execução fora de escopo. |
| R04 | Policy Deny, aprovação rejeitada/expirada e autorização antiga; retry não contorna governança nem reutiliza autorização. |
| R05 | Executor faltante/claim já registrado e resultado desconhecido; retry delegado não libera escrita sem prova de segurança. Após intervenção administrativa, recuperação qualificada. |
| R06 | OnDemand com falha terminal e overrides; retry ligado ao pedido anterior, parâmetros congelados e registro terminal original imutável. Novo pedido de negócio permanece distinto. |
| R07 | Retry de drift fora da janela permanece bloqueado para remediação; retry de criação/atualização ou operação explícita mantém regra original. |
| R08 | Identidade sem autorização não pede retry de stack/namespace alheio; não pode editar spec/status/Workflow. CLI JSON, razões, auditoria e projeções Backstage/MCP coerentes. |
| R09 | Upgrade preserva stacks, backend/state key, comportamento automático e mecanismo administrativo legado; sem mudança de intenção GitOps por executar CLI retry. |

## 10. Referência de mercado

- [Burrito — Sync Windows](https://docs.burrito.tf/latest/user-guide/sync-windows/): inspiração para allow/deny temporais. O IaC Stack propõe escopo deliberadamente menor: autorizar temporalmente **apenas correção de drift detectado no ciclo periódico**, não todo apply.

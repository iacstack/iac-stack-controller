# RFC-002 — Observabilidade opcional e dashboard de frota

- **Status:** implementação publicada na v0.5.0. Os registros históricos abaixo delimitam a validação Kind de 23/12/2026; EKS permanece NOT_RUN/adiado e não há claim de homologação AWS ou produção.
- **Baseline:** IaC Stack Controller v0.4.0.
- **Prioridade:** próxima evolução do controller após o encerramento da RFC-001; antecipar a fundação de observabilidade e a validação de escala do roadmap Q1 2027.
- **Relacionados:** [roadmap](../product-roadmap.md), [contrato de execução](../iacstack-execution-contract.md), [visão da frota](../fleet-overview.md), [RFC-001](rfc-001-iac-policy-gate-integration.md), [RFC-003](rfc-003-ondemand-overrides.md).

## 1. Problema e objetivo

Um operador de plataforma não deve precisar abrir cada IaCStack para descobrir quais stacks estão saudáveis, aguardando decisão, bloqueadas, com drift ou em falha. A CLI atual permite investigar a frota e a tentativa. Esta RFC complementa essa experiência com métricas e uma visão operacional agregada e filtrável que permita detectar problemas e direcionar o operador para a causa.

Grafana é uma opção de visualização, não um componente do produto. O controller continua responsável pela coordenação das execuções, não por armazenar séries históricas ou servir uma interface web.

## 2. Arquitetura e responsabilidades

```text
 IaCStack status / transições observadas
                |
        IaC Stack Controller
                | /metrics
                v
    Prometheus existente (ou compatível)
                |
                v
      Grafana existente + dashboard JSON
                |
      alertas opcionais / investigação no kubectl
```

- O controller expõe métricas Prometheus, obtidas das transições conhecidas e do cache/informer já existente. Não cria um watch ou chamada à API por stack para cada scrape.
- Prometheus ou coletor compatível coleta e retém métricas. Grafana consulta o datasource; não acessa o controller diretamente, não executa workflows, não autoriza nem aprova mudanças.
- A entrega oficial inclui um dashboard JSON importável em uma instalação existente do Grafana, instruções de instalação, ServiceMonitor e PrometheusRule opt-in quando fizer sentido. Não instala nem depende de Grafana, Prometheus Operator, Alertmanager, Loki ou banco adicional no chart obrigatório. O chart já possui um Service de métricas na porta 8080.
- A CLI e a API seguem como interfaces primárias para detalhes da tentativa, logs, relatório, política e aprovação. A autorização do dashboard é responsabilidade do ambiente que coleta e disponibiliza as métricas.

## 3. Baseline real e estratégia incremental

O [coletor existente](../../internal/observability/metrics.go) já expõe condições, fases, atividade, suspensão, geração observada, drift, timestamps, retry, agregados de esperas e eventos. Reutilizar antes de criar métricas novas; preservar nomes, tipos, labels e semântica existentes.

| Sinal existente | Uso no dashboard |
| --- | --- |
| `iacstack_resource_health_available` | Distinguir coleta saudável de dados indisponíveis. |
| `iacstack_condition{namespace,stack,condition,reason}`, `iacstack_execution_phase`, `iacstack_observed_generation_current` | Saúde e atualidade do estado. |
| `iacstack_execution_active`, `iacstack_active_executions`, `iacstack_blocked_executions`, `iacstack_suspended` | Operação, concorrência e bloqueios. |
| `iacstack_drift_pending`, `iacstack_last_drift_timestamp_seconds`, `iacstack_last_check_timestamp_seconds`, `iacstack_last_success_timestamp_seconds` | Drift conhecido, idade da checagem e última confirmação de convergência. |
| `iacstack_waiting_executions{kind}`, `iacstack_oldest_wait_timestamp_seconds{kind}` | Esperas conhecidas; distinguir aprovação gerenciada de espera genérica. |
| `iacstack_executions_total{phase,trigger}`, `iacstack_execution_duration_seconds{phase}`, `iacstack_cron_reservation_delay_seconds` | Frequência de tentativas, p95 do ciclo e latência de reservas elegíveis. |
| `iacstack_contract_errors_total`, `iacstack_drift_detected_total{trigger}`, `iacstack_retries_total{trigger}`, `iacstack_retry_attempts`, `iacstack_authorization_requests_total` | Diagnóstico de falhas, drift/retry e autorização. |

### 3.1 Evoluções aditivas implementadas na candidata

Nomes e dimensões abaixo estão congelados no [contrato de observabilidade](../observability-contract.md) e nos testes. O inventário anterior permanece compatível.

| Métrica | Tipo | Dimensões limitadas | Semântica |
| --- | --- | --- | --- |
| `iacstack_stack_state` | Gauge 1; série atual | namespace, stack, state | Estado de frota derivado do mesmo modelo usado pela CLI. Estado desconhecido quando a geração/condição não é atual; Idle não implica Ready nem drift conhecido. |
| `iacstack_policy_decision` | Gauge | namespace, stack, decision | Decisão diagnóstica apenas quando vinculada à tentativa atual. Valores enumerados AutoApply (Allow), RequireApproval, Deny e Unknown; vínculo exato com UID, geração, revisão, sequência e Workflow UID; erro técnico só quando comprovado, não deduzido da ausência de dados. |
| `iacstack_policy_decisions_total` | Counter | decision | Transições observadas de decisão da tentativa, sem contar scrapes, reenvios ou mudanças irrelevantes. Não representa uma trilha de auditoria exata. |
| `iacstack_approval_wait_start_timestamp_seconds` | Gauge | namespace, stack | Momento do início de uma espera gerenciada vigente, quando conhecido; `time() - ...` para alertas e painéis. |
| `iacstack_run_request_health_available` | Gauge 0/1 | nenhuma | Disponibilidade da leitura do cache de pedidos, separada de contagens vazias. |
| `iacstack_run_requests` | Gauge | namespace, phase enumerada | Pedidos retidos por fase; sem nome, UID, hash ou inputs nos labels. Retenção altera o total. |
| `iacstack_run_requests_oldest_pending_timestamp_seconds` | Gauge | namespace | Criação conhecida mais antiga entre os pedidos ainda na fila; ausência não inventa zero/idade. |

`iacstack_approval_wait_duration_seconds`: **não implementado / N/A**. A espera concluída não recebeu histograma sem garantia suficiente de timestamps/vínculo; a candidata usa o início observado da espera gerenciada atual. Não foi acrescentada dimensão inferida de engine.

- Aproveitar a projeção genérica do contrato de política da RFC-001: não importar Policy Gate ou OPA no binário do controller. A decisão é um diagnóstico do workflow, não uma autorização do controller. Não inventar engine a partir de nomes de workflow; só adicionar dimensão por engine se existir campo estruturado limitado e evidência de sua utilidade.
- Separar snapshot (gauge) de contador/histograma de transições. Não garantir contagem exatamente uma vez após troca de líder ou restart; a auditoria autoritativa está na identidade e evidência da tentativa. Documentar resets e evitar dupla contagem de réplicas.
- Manter labels de valores limitados. Não usar Workflow UID, attempt ID, request ID, SHA, valor de input, mensagem livre, credencial, nome de política arbitrário ou endereço de recurso. As labels namespace/stack existentes são úteis para gauges de inspeção, mas têm cardinalidade proporcional à frota; não proliferá-las em todos os counters/histogramas. Não renomear as existentes.
- Dados ausentes, condições obsoletas ou drift desconhecido não significam sucesso, ausência de drift ou zero falhas. Distinção explícita de métricas indisponíveis, stacks suspensas e dados antigos. Suportar instalação namespaced e cluster-wide, com escopo correto do cache.

## 4. Dashboard oficial e alertas

Artefatos em `examples/observability/`: JSON Grafana completo/importável, ServiceMonitor, regras Prometheus standalone e PrometheusRule equivalentes, exemplo Alertmanager sem destinatário e README. Datasource selecionável, sem URL fixa, credencial, plugin ou dependência obrigatória. O dashboard usa componentes e tema nativos, wordmark textual discreto IaC Stack e hierarquia de azul/âmbar/vermelho; não depende de logo/asset externo ou kit de marca. Cards abrem a tabela com View, namespace e stack preservados. A filtragem acontece depois da qualificação do cache, deduplicação e conflitos entre réplicas. Na candidata v0.9.1, DriftDetected filtra a evidência atual em `iacstack_drift_detected` e mantém o State real, inclusive approval. Os registros de testes históricos mantêm o nome original. Links relativos à base configurada do Grafana foram exercitados também com `/grafana/`.

Layout, em ordem de uso:

1. **Saúde da frota:** total, ready/no changes, execução ativa, aguardando aprovação, bloqueadas, drift pendente, falha, suspensas e desconhecidas. Filtros por datasource, cluster (label externa do coletor, quando configurada), namespace e stack. Mostrar data quality: scrape/cache indisponível ou estado antigo.
2. **Fila e performance:** tentativas por gatilho/resultado, duração p50/p95, esperas, atraso do cron, concorrência e retries; investigar o motivo sem confundir espera de workflow com aprovação humana.
3. **Governança:** decisão de política atual, denials e erros técnicos comprovados, taxa de decisões e idade de aprovações pendentes. Não exibir findings, plano, output ou state.
4. **Ação operacional:** tabela com stack, namespace, condição, motivo conhecido, drift, idade/última checagem; instrução/link de diagnóstico pela CLI. Não incluir ações de aprovação ou execução no dashboard.

Alertas de referência, desativados por padrão e com limites configuráveis conforme ambiente:

- Espera gerenciada atual acima de 24 horas, apenas com timestamp confiável. A métrica antiga de espera global serve para sinalizar a frota; a por-stack identifica a causa quando disponível.
- Falhas/retries repetidos, separando falha corrente de uma antiga. Confirmar semântica de tentativas consecutivas antes de sugerir um limiar de três.
- Alta taxa de denials ou erro técnico, distinguindo bloqueio legítimo de falha da avaliação.
- Drift pendente prolongado; frequência de drift agregada. Alertas por stack só com histórico válido.
- Métricas ausentes/coleta indisponível; atraso significativo de reserva de cron. Não prometer que todos os slots perdidos são monitorados pelo histograma de reservas.

O pacote de alertas é independente e opt-in: PrometheusRule quando o operador já usa Prometheus Operator, regras Prometheus equivalentes quando usa instalação independente, e exemplo de rota/receiver do Alertmanager sem destinatário ou segredo real. O time integra seus canais (Slack, e-mail, webhook etc.) e controla severidades, agrupamento, silences, encaminhamento e retenção. Nenhum Alertmanager é instalado ou configurado automaticamente; nenhuma notificação concede autorização para execução. Testar as regras com entradas sintéticas e verificar entrega em um receiver local descartável, sem enviar a canais reais.

SLOs operacionais são exemplos parametrizáveis (tempo de reserva, latência/capacidade, disponibilidade de observação); não definir um SLA universal nem contabilizar o tempo de aprovação humana como falha de performance sem explicar a medida.

## 5. Segurança e escopo

O endpoint de métricas não deve ser publicado na internet. Usar scrape dentro de rede/namespace autorizados, NetworkPolicy, autenticação quando fornecida pelo ambiente e TLS conforme a instalação. Não abrir acesso irrestrito só para usar o exemplo. ServiceMonitor e alerta dependem dos CRDs do Prometheus Operator e não podem impedir a instalação em clusters sem ele. Grafana/Prometheus podem enxergar métricas coletadas de múltiplos namespaces; o RBAC Kubernetes dos usuários da CLI não é automaticamente transferido ao datasource. Separar datasources/acesso conforme domínios e classificação, documentar esse limite. Nenhuma métrica contém inputs, state, planos, evidências completas, secrets ou identidades de aprovadores.

## 6. Implementação e homologação

- Inventariar métricas atuais, modelar o estado de frota compartilhado entre CLI e observabilidade, congelar semântica/documentação e implementar somente lacunas úteis; preservar os contratos públicos.
- Adicionar testes de unidade e contrato: labels e tipos, estados desconhecidos/obsoletos, ausência de dados, decisões vinculadas ao Workflow UID, espera nativa vs gerenciada, restart/leader election, contadores sem duplicação por scrape, não vazamento de dados sensíveis.
- Testar dashboard de verdade no Grafana/Prometheus descartáveis no Kind; validar JSON, datasource variável, consultas/alertas (incluindo ausência de dados), filtros e exportações. Demonstrar estados ready, waiting, approval, blocked, failed, drift e suspended. Instalação do controller sem stack de observabilidade continua funcional.
- Antecipar o ensaio de frota previsto na Sprint 4: 100 stacks em estados mistos, concorrência crescente e limitada por configuração, registrar CPU/memória, latência/fila, duração de scrape e cardinalidade antes/depois; verificar isolamento por namespace, exclusividade, recuperação e ausência de apply duplicado. Não interpretar 100 stacks como 100 applies simultâneos. Guardar evidências no Labs e publicar só o resumo reproduzível necessário.
- Qualificar release: PRs pequenos, testes existentes, Helm renderizado com/sem recursos opcionais, upgrade desde v0.4.0 preservando UID/state e CRDs, documentação EN/PT-BR. Não publicar uma nova versão somente para distribuir dashboard, quando os sinais existentes bastarem. Se houver mudança de binário, incluir na candidata da próxima evolução.

## 7. Fora do escopo

UI nativa, banco de histórico, aprovação por Grafana, controle de ambientes externos, agregação multicluster no controller, transformar métricas em trilha de auditoria, coleta de relatórios de política, implementar MCP ou Backstage nesta RFC. Uma visualização central multi-cluster pode ser feita pelo stack de observabilidade do operador.

## 8. Critérios de aceite

- A instalação padrão permanece independente do Prometheus/Grafana.
- Um usuário importa o dashboard e vê dados reais de uma instalação em Kind sem modificar o código.
- Dashboard comunica corretamente disponibilidade, estados/esperas e desconhecidos, com filtros e alertas opcionais.
- Métricas novas são aditivas, limitadas e verificadas; nenhuma decisão inexata é publicada como autorização.
- Evidência de escala e upgrade disponível; nenhuma regressão de segurança ou execução.
- Publicar documentação visual e concisa; detalhes avançados e matriz de homologação separados da introdução.

## 9. Registro técnico da candidata — 23/12/2026

O [registro técnico compacto de 23/12](evidence/rfc-002-003-kind-20261223.md) e seu [JSON](evidence/rfc-002-003-kind-20261223.json) vinculam os snapshots ensaiados à referência pública `09fe1ef`, aos digests dos artefatos e às regressões de 40/42 casos, separando unidade, Kind, fonte e site. Não somam resultados históricos nem qualificam um novo artefato de main.

### Artefatos e limites

Runtime privado testado: fonte `edbb4ca2e1f45be8806a6c0893b2b72da4aa0fb6`, tree `39d63c5d1cdbf3d2b10649683f5bdb941bc55b9c`. Dashboard atual: fonte `4af31ee6eb8b507e25978bc448f92151ab72ad83`, SHA-256 `497500b3a6b9ddf8b87b028dc19334308e190e203dce516bb673c53fca3d15a9`. São identidades diferentes: as melhorias de apresentação/drilldown não mudaram Go, API, CRDs, binários ou a matriz dos motores. Snapshots anteriores permanecem históricos, sem reutilizar seu digest como se fosse atual.

Prometheus 3.17.0, Grafana 13.4.0 e Alertmanager 0.35.1 reais em Kind isolado; imagens identificadas por digest. Dois controllers, `watchAllNamespaces: true`; descoberta por Pod e RBAC de leitura no namespace autorizado, sem leitura de secrets ou escrita em stacks/workflows. Nenhuma dependência dessas ferramentas entrou na instalação padrão. Notificações foram entregues apenas a receiver local descartável. A publicação de artefatos continua sujeita aos gates normais, inclusive licenciamento; não há declaração de release nem de execução EKS/AWS neste registro.

### Resultados demonstrados

A revisão independente anterior cobriu a projeção/binário e o snapshot anterior de consultas. As mudanças posteriores de apresentação e drilldown têm identidade própria, os testes abaixo e revisão do PR antes de integrar; não herdam automaticamente o parecer do snapshot antigo.

| Verificação | Resultado delimitado |
| --- | --- |
| Projeção compartilhada e segurança dos sinais | Testes de Go/CLI/contrato, limites de labels e revisão técnica independente da projeção/consultas; revisão de bindings após alteração apenas da annotation de revisão. Diagnósticos antigos não passam por atuais. |
| Importação e consultas atuais | JSON nativo de 31 painéis, 27 consultas reais aprovadas no parser PromQL e nas APIs reais Prometheus/Grafana; 11 variantes View extraídas da expressão real da tabela. |
| HA, ausência e desconhecidos | Fixtures promtool cobrem conflito entre réplicas antes de filtrar estado, escopos mistos com alvo indisponível, drift sobreposto a approval e mesmos nomes em namespaces distintos. Interrupção controlada da descoberta de scrape distinguiu indisponível de frota vazia e foi restaurada. |
| Alertas | Regras oficiais carregadas; casos sintéticos temporizados e entrega ao receiver local, separados dos resultados de binding de stacks reais. Nenhum canal externo. |
| Primeira frota de 100 | Snapshot original com oito grupos de fixture e sete estados projetados mistos e concorrência por semáforo 4. Os quatro holds atingiram depois seus prazos configurados: novo checkpoint explícito registra essa expiração, sem reclassificar o snapshot anterior. |
| Frota nova com drift real | 100 IaCStacks reconciliados: 50 Ready, 20 Idle, 10 Suspended, 10 Blocked, 6 Failed, 2 Running, 2 Waiting approval. Os mesmos dois approval possuem drift, não são dois estados extras. 50 Ready leram alvos ConfigMap e compararam o valor desejado declarado; dois casos tiveram baseline NoChanges, alteração externa rastreada por UID/resourceVersion sem editar spec e nova checagem normal aguardando aprovação antes de claim. Fixture local sem implementação de apply, separada dos exemplos públicos. |
| Cards, tabela e filtros | Todos os 100 registros DOM conferidos com CLI e conjuntos Prometheus; dez links de cards e View, escopo namespace/stack, mesmo nome em dois namespaces, Estado approval preservado no filtro Drifted. Desktop nativo 1920×1080/DPR1, mobile Chromium 390×844 sem overflow da página, console sem erro grave. Tabela larga usa rolagem interna; não equivale a teste de telefone físico/Safari. |
| Grafana em subpath | Instância efêmera 13.4.0 com serve_from_sub_path `/grafana/`, JSON exato e datasource real: click Drifted preservou caminho, namespace, stack, View e tempo, mostrando dois approval com drift. Viewer sem permissão de salvar. Instância e browser removidos depois do teste. |
| Troca de líder e exclusividade | Dois handoffs reais distintos, coordenados com casos de request após claim e após reserva CAS antes de criar Workflow. Observador read-only preservou as mesmas 100 identidades, 15 pedidos terminados, 54 workflows e 15 efeitos da frota original; dois alvos atuais de scrape/cache confirmados após recuperação. Casos ativos de request possuem seus registros separados. Janelas antigas sem handoff não foram aprovadas. |
| Upgrade | Candidata instalada após v0.4.0, CRDs explícitos, duas réplicas, reconciliação real posterior com mesmo Stack UID, backend/state key e identidades de recursos. É aceite Kind delimitado, não publicação nem upgrade de ambiente externo. |

As 100 stacks selecionadas emitem **200 séries de `iacstack_stack_state` = 100 × 2 réplicas**. CPU, RSS, scrape e cardinalidade do processo/TSDB também incluem a frota anterior e outros namespaces: os registros antes/depois não atribuem esse custo exclusivamente às 100 novas. Semáforo máximo observado 4; 100 stacks não significa 100 applies concorrentes. Duração p95 inclui pausa humana e deadlines das fixtures, não CPU nem SLO universal. Nenhum status ou métrica foi injetado para compor o dashboard.

### Reprodução e pendências

Os artefatos públicos reproduzíveis estão em [examples/observability](../../examples/observability/README.md), [contrato dos sinais](../observability-contract.md), [fixtures de regras](../../tests/observability/rules.test.yaml), [queries do dashboard](../../tests/observability/dashboard.test.json) e [drilldown](../../tests/observability/drilldown.test.json). Execute os geradores `check_assets.py` e `check_drilldown.py` com arquivos temporários, depois `promtool check rules` e `promtool test rules` com as fixtures e nomes de arquivos correspondentes. Importe o JSON exato no Grafana, selecione datasource/job/namespace/stack e compare cards, View/tabela e `kubectl iacstack list/status`.

Para repetir drift real em ambiente descartável autorizado, use um workflow que leia o alvo e compare com o valor desejado da spec: confirme primeiro NoChanges/Ready, altere somente o alvo com precondition de UID/resourceVersion, solicite uma nova checagem normal e mantenha a decisão antes de claim/apply. Não substitua a spec nem injete status para produzir drift. Faça a carga de estados termináveis antes dos holds, limite concorrência, preserve evidência por snapshot e remova apenas os recursos próprios sem aprovar os holds durante cleanup. A fixture de carga e seus hooks são material de teste, não contrato público de execução.

Fora deste aceite: EKS adiado pelo mantenedor para futura sessão Labs, sem dispensar o gate vigente de release; canais reais de alerta, telefone físico/Safari e outros ambientes/versões de Grafana não testados. Não se reivindica CNI NetworkPolicy aplicada no Kind padrão, auditoria exatamente uma vez, escala ilimitada ou conformidade de produção. O histograma de espera concluída permanece N/A; evidência persistida da tentativa continua autoritativa.

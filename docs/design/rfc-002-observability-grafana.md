# RFC-002 — Observabilidade opcional e dashboard de frota

- **Status:** proposta para implementação e homologação; não representa funcionalidade já lançada.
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

### 3.1 Evoluções aditivas propostas

Nomes de novas métricas abaixo são propostos, a serem congelados após revisar a implementação e seus testes de contrato.

| Métrica | Tipo | Dimensões limitadas | Semântica |
| --- | --- | --- | --- |
| `iacstack_stack_state` | Gauge (0/1 ou série atual) | namespace, stack, state | Estado de frota derivado do mesmo modelo usado pela CLI. Reutilizar métricas existentes se o mesmo resultado puder ser obtido sem duplicar séries. |
| `iacstack_policy_decision` | Gauge | namespace, stack, decision | Decisão diagnóstica apenas quando vinculada à tentativa atual. Valores enumerados (Allow/AutoApply, RequireApproval, Deny e ausência/Unknown); normalização documentada; erro técnico só quando comprovado, não deduzido da ausência de dados. |
| `iacstack_policy_decisions_total` | Counter | decision | Transições observadas de decisão da tentativa, sem contar scrapes, reenvios ou mudanças irrelevantes. Não representa uma trilha de auditoria exata. |
| `iacstack_approval_wait_start_timestamp_seconds` | Gauge | namespace, stack | Momento do início de uma espera gerenciada vigente, quando conhecido; `time() - ...` para alertas e painéis. |
| `iacstack_approval_wait_duration_seconds` | Histogram (opcional) | outcome limitado | Tempo de espera concluída somente se ambos timestamps e vínculo forem confiáveis; caso contrário, não introduzir a métrica. |

- Aproveitar a projeção genérica do contrato de política da RFC-001: não importar Policy Gate ou OPA no binário do controller. A decisão é um diagnóstico do workflow, não uma autorização do controller. Não inventar engine a partir de nomes de workflow; só adicionar dimensão por engine se existir campo estruturado limitado e evidência de sua utilidade.
- Separar snapshot (gauge) de contador/histograma de transições. Não garantir contagem exatamente uma vez após troca de líder ou restart; a auditoria autoritativa está na identidade e evidência da tentativa. Documentar resets e evitar dupla contagem de réplicas.
- Manter labels de valores limitados. Não usar Workflow UID, attempt ID, request ID, SHA, valor de input, mensagem livre, credencial, nome de política arbitrário ou endereço de recurso. As labels namespace/stack existentes são úteis para gauges de inspeção, mas têm cardinalidade proporcional à frota; não proliferá-las em todos os counters/histogramas. Não renomear as existentes.
- Dados ausentes, condições obsoletas ou drift desconhecido não significam sucesso, ausência de drift ou zero falhas. Distinção explícita de métricas indisponíveis, stacks suspensas e dados antigos. Suportar instalação namespaced e cluster-wide, com escopo correto do cache.

## 4. Dashboard oficial e alertas

Proposta de localização: `examples/observability/grafana-dashboard.json`, `examples/observability/service-monitor.yaml`, `examples/observability/prometheus-rules.yaml`, `examples/observability/alertmanager-routing.example.yaml` e README. Provisionamento/importação convencional, datasource selecionável, sem credenciais, URLs fixas ou plugin de Grafana obrigatório. O dashboard usa a identidade visual do IaC Stack (logo oficial, azul escuro e azul claro, hierarquia de cores acessível e legibilidade em desktop/mobile), sem alterar o tema global do Grafana. Se houver logo em painel de texto, servir a imagem de origem controlada/local e evitar scripts, plugins ou requisições externas obrigatórias. Garantir que o dashboard continue compreensível sem imagem ou em tema claro.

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

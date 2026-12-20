---
title: Observabilidade
description: Acompanhe condições de stacks, logs do controller, métricas de execução e drift.
weight: 15
---

Use a API do Kubernetes para saber o estado atual de uma stack, os logs para investigar decisões e falhas, e as métricas para acompanhar o conjunto de stacks ao longo do tempo.

| Sinal | Onde consultar | O que responde |
| --- | --- | --- |
| Status e eventos | `kubectl describe iacstack`, `kubectl get iacstack -o yaml` | Qual geração foi observada? Qual tentativa está registrada? Por que a reconciliação está aguardando, bloqueada ou falhou? |
| Logs JSON do controller | stdout dos Pods do IaC Stack Controller | O que aconteceu na reconciliação, no registro da execução ou na autorização? Correlacione por stack, namespace e, quando presentes, `workflow` ou `intentHash`. |
| Logs e artefatos da pipeline | UI do Argo ou Pods do Workflow | O que o Terraform ou OpenTofu, o backend ou o passo de política reportou? |
| Métricas | `GET /metrics` no controller, porta `8080` | Quantas tentativas estão ativas? Quais stacks têm drift pendente? Quanto tempo as tentativas levam? |

Para seguir uma stack específica entre esses sinais, use o [guia de troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).


Para investigar uma stack específica, comece pelo [`kubectl iacstack status`]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).
## Consulte as métricas e a saúde do processo

Para inspecionar uma réplica localmente, encaminhe as portas do Deployment.

```bash
kubectl -n platform-system port-forward deployment/iacstack-controller 18080:8080 18081:8081
```

Em outro terminal:

```bash
curl -fsS http://127.0.0.1:18080/metrics | grep '^iacstack_'
curl -fsS http://127.0.0.1:18081/healthz
curl -fsS http://127.0.0.1:18081/readyz
```

As probes indicam a saúde do processo. Para saber se uma stack convergiu, confira a geração e as condições do CR. Alguns contadores aparecem depois que o processo observa a primeira transição correspondente.

| Métricas do controller | O que medem |
| --- | --- |
| `iacstack_condition`, `iacstack_execution_phase` | Condição e fase persistidas por stack. A série atual tem valor 1. |
| `iacstack_execution_active`, `iacstack_suspended`, `iacstack_observed_generation_current` | Tentativa registrada sem término, stack suspensa e status para a geração atual. Confirme a atividade dos Pods no Argo. |
| `iacstack_drift_pending`, `iacstack_last_drift_timestamp_seconds` | Drift reportado ainda sem convergência confirmada e o instante da última detecção. Série de drift ausente significa estado desconhecido. |
| `iacstack_last_check_timestamp_seconds`, `iacstack_last_success_timestamp_seconds`, `iacstack_execution_scheduled_timestamp_seconds`, `iacstack_retry_attempts` | Última tentativa concluída, último resultado `Ready`, agendamento da tentativa registrada e seu número de retry. |
| `iacstack_active_executions`, `iacstack_blocked_executions`, `iacstack_resource_health_available` | Totais no cache de tentativas sem término e stacks com `ReconcileBlocked` na geração atual, além da disponibilidade da leitura do cache. |
| `iacstack_executions_total`, `iacstack_contract_errors_total`, `iacstack_drift_detected_total`, `iacstack_retries_total`, `iacstack_authorization_requests_total` | Contadores locais de transições persistidas observadas pelo processo. O contador de autorização registra concessões observadas e os contadores reiniciam com o processo. |
| `iacstack_execution_duration_seconds` | Histograma do agendamento ao término, incluindo espera por aprovação. |

## Integre com sua plataforma

Configure o Prometheus ou um coletor compatível para coletar `/metrics` de cada Pod do controller na porta `8080`. Use descoberta de Pods ou um `ServiceMonitor` com um Service e o Prometheus Operator já configurados. A instalação base expõe o endpoint, logs JSON em stdout e Events na API Kubernetes. A coleta, retenção, dashboards e alertas são configurados na plataforma.

Os gauges por stack usam os labels `namespace` e `stack`. Os exemplos a seguir filtram os resultados por réplicas com cache disponível e usam `max` para evitar duplicar a mesma stack. Eles assumem que o scrape preserva os labels `job` e `instance` em comum entre as métricas do controller. Selecione o cluster e o job da instalação se o backend receber métricas de vários clusters.

```promql
max by (namespace, stack, reason) (
  iacstack_condition{condition="Failed"}
  and on (job, instance) (iacstack_resource_health_available == 1)
)
```

```promql
max by (namespace, stack) (
  iacstack_drift_pending
  and on (job, instance) (iacstack_resource_health_available == 1)
) == 1
```

Para alertar sobre tentativas longas, calcule a idade pelo timestamp de agendamento somente quando `iacstack_execution_active` estiver em 1. Escolha um limite que considere o tempo previsto de aprovação. Para investigar falhas internas sem mudança persistida no status, consulte os logs e as métricas de reconciliação do controller-runtime. Use a condição do CR e o Workflow para confirmar incidentes quando as réplicas divergirem temporariamente.

Colete os logs dos Pods do controller e dos runners no agregador de logs do cluster e conserve o namespace e o nome do Pod na ingestão. O controller usa nível `info` por padrão. Para uma investigação temporária de contrato ou reconciliação, configure `--zap-log-level=debug` no Deployment pelo mecanismo que gerencia sua instalação e retorne a `info` depois.

[Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [UI do Argo Workflows]({{< relref "/docs/operations/argo-ui" >}})

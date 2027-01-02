---
title: Observabilidade
description: Acompanhe condições de stacks, logs do controller, métricas de execução e drift.
keywords: ["observabilidade", "visibilidade", "monitoramento"]
weight: 15
---

Use a API do Kubernetes para saber o estado atual de uma stack, os logs para investigar decisões e falhas, e as métricas para acompanhar o conjunto de stacks ao longo do tempo.

## Do painel até a etapa que falhou

1. **Localize a Stack.** No [exemplo do Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}), `rds-transactions` esgotou as tentativas. Anote cluster, namespace e nome. Sem Grafana, use `kubectl iacstack list -A` se tiver permissão.
2. **Confirme a tentativa.** No cluster correto, use `kubectl iacstack status STACK -n NAMESPACE` com esses valores. Confira geração observada, UID do workflow e próxima ação. Uma observação ausente ou antiga deixa o resultado desconhecido.
3. **Descubra a causa.** Consulte [etapas e logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) daquela execução. Verifique o destino e o lock do state antes de repetir um apply que pode ter alterado parte dos recursos. Para uma operação individual, consulte a [RunRequest]({{< relref "/docs/reference/run-requests" >}}).

O controller expõe métricas, logs JSON, status e eventos. A plataforma configura coleta, retenção, painéis e alertas. O painel do Grafana é de leitura. Para ver vários clusters, colete métricas de cada instalação e preserve um identificador distinto por cluster.

## Escolha o sinal

| Sinal | Onde consultar | O que responde |
| --- | --- | --- |
| Status e eventos | `kubectl describe iacstack`, `kubectl get iacstack -o yaml` | Qual geração foi observada? Qual tentativa está registrada? Por que a reconciliação está aguardando, bloqueada ou falhou? |
| Logs JSON do controller | stdout dos Pods do IaC Stack Controller | O que aconteceu na reconciliação, no registro da execução ou na autorização? Correlacione por stack, namespace e, quando presentes, `workflow` ou `intentHash`. |
| Logs e artefatos da pipeline | UI do Argo ou Pods do Workflow · Tekton: PipelineRun → TaskRun → Pod | O que o Terraform ou OpenTofu, o backend ou o passo de política reportou? |
| Métricas | `GET /metrics` no controller, porta `8080` | Quantas tentativas estão ativas? Quais stacks têm drift pendente? Quanto tempo as tentativas levam? |

**Logs no Tekton.** No Quickstart, leia o nome e o UID da PipelineRun na Stack. Substitua `RUN` pelo nome e confira o UID antes de procurar a TaskRun com `SUCCEEDED=False`. Use o nome da coluna `POD` no último comando.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart \
  -o jsonpath='{.status.execution.workflow}{" "}{.status.execution.workflowUID}{"\n"}'
kubectl get pipelinerun RUN -n tekton -o jsonpath='{.metadata.uid}{"\n"}'
kubectl get taskruns -n tekton -l tekton.dev/pipelineRun=RUN \
  -o custom-columns='TASKRUN:.metadata.name,SUCCEEDED:.status.conditions[?(@.type=="Succeeded")].status,POD:.status.podName'
kubectl logs -n tekton pod/POD --all-containers=true --prefix=true
```

Se não houver Pod, consulte `kubectl describe taskrun TASKRUN -n tekton`. Uma CustomRun aguardando aprovação é uma pausa prevista.

Na v0.9.2, uma alteração de agenda pode preservar o plano e a geração original da execução. Enquanto o status ou a Condition não observar a nova geração, o estado da frota e a decisão aparecem como desconhecidos. Após a atualização, a mesma aprovação válida pode voltar a mostrar o instante original da espera. Confira UID, revisão e prazo no recurso. Métricas não autorizam apply.

O [contrato completo de métricas](https://github.com/iacstack/iac-stack-controller/blob/main/docs/observability-contract.md) define labels, atualização, semântica de réplicas e limites conhecidos. Para conectar as ferramentas passo a passo, use [Sua frota no Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

## Cinco métricas instantâneas

| Métrica | Interpretação |
| --- | --- |
| `iacstack_drift_monitoring_configured` | Um indica intervalo ou Cron válido no modo contínuo para Apply. Zero inclui OnDemand válido sem monitoramento. Suspender a stack preserva a configuração. Intenção inválida ou indisponível omite a série. |
| `iacstack_retry_eligible` | Zero indica inelegibilidade observada. Ausência deixa o resultado desconhecido. Consulte a razão no status e verifique o RBAC do solicitante. |
| `iacstack_next_remediation_window_timestamp_seconds` | Instante Unix em segundos para uma abertura calculável durante espera periódica. Não preencha lacunas com zero. |
| `iacstack_execution_engine` | Uma série com valor 1 e `engine` igual a `argo`, `tekton` ou `unknown`, conforme o vínculo observado. |
| `iacstack_check_requests` | Pedidos de checagem retidos por namespace e fase. Ausência do namespace deixa a contagem desconhecida. |

As quatro primeiras usam namespace e stack. Consulte `iacstack_resource_health_available` e a idade do scrape. A família de checagens usa seu próprio cache. Confira a presença de `iacstack_check_requests{phase="Unknown"}` por instância e namespace. Elimine duplicações entre réplicas antes de agregar. Nenhum desses sinais autoriza escrita.

## Dashboard de frota (opcional)

Siga o [guia curto de importação]({{< relref "/docs/tutorials/fleet-dashboard" >}}) para usar o dashboard completo com seu Grafana e Prometheus. Estados obsoletos, ausência de dados e divergência entre réplicas não são apresentados como sucesso. A instalação padrão permanece independente dessas ferramentas.

Clique num card de estado ou use **View** para investigar as linhas correspondentes, preservando namespace e stack. Drift é uma flag independente: uma stack aguardando aprovação também pode aparecer em DriftDetected.

Os novos sinais `iacstack_stack_state`, `iacstack_policy_decision` e `iacstack_approval_wait_start_timestamp_seconds` mostram classificação atual, diagnóstico de política vinculado e início observado da espera gerenciada. `iacstack_policy_decisions_total` conta transições observadas, não scrapes. A fila individual usa `iacstack_run_requests{namespace,phase}`, disponibilidade separada e timestamp conhecido do pedido pendente mais antigo; retenção altera esses totais. A decisão de política e a submissão de pedido não concedem autorização.

[Baixe o JSON]({{< site-asset "examples/observability/grafana-dashboard.json" >}}), abra **Dashboards → New → Import** e escolha datasource Prometheus, job do Controller e namespace. O cabeçalho Text nativo inclui o símbolo público aprovado com título em texto independente. O [guia de integração]({{< relref "/docs/tutorials/fleet-dashboard#header-symbol" >}}) explica como usar uma URL HTTPS interna acessível pelo navegador ou manter somente o título.

![Dashboard de frota IaC Stack]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*Captura aprovada do Grafana com dados de laboratório registrados e nomes demonstrativos.*

## Consulte as métricas e a saúde do processo

Para inspecionar uma réplica localmente, encaminhe as portas do Deployment.

```bash
kubectl -n iacstack-system port-forward deployment/iacstack-controller 18080:8080 18081:8081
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
| `iacstack_drift_detected`, `iacstack_drift_observation_state` | Na v0.9.2, a primeira série vale 1 para Detected e 0 para InSync. A primeira série fica ausente quando o estado é Unknown. A segunda identifica o estado. |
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
  iacstack_drift_detected
  and on (job, instance) (iacstack_resource_health_available == 1)
) == 1
```

Para alertar sobre tentativas longas, calcule a idade pelo timestamp de agendamento somente quando `iacstack_execution_active` estiver em 1. Escolha um limite que considere o tempo previsto de aprovação. Para investigar falhas internas sem mudança persistida no status, consulte os logs e as métricas de reconciliação do controller-runtime. Use a condição do CR e o Workflow para confirmar incidentes quando as réplicas divergirem temporariamente.

Colete os logs dos Pods do controller e dos runners no agregador de logs do cluster e conserve o namespace e o nome do Pod na ingestão. O controller usa nível `info` por padrão. Para uma investigação temporária de contrato ou reconciliação, configure `--zap-log-level=debug` no Deployment pelo mecanismo que gerencia sua instalação e retorne a `info` depois.

## Alertas opcionais

**O Prometheus avalia as regras; o Alertmanager agrupa e roteia os alertas ativos.** O Controller expõe métricas e não envia notificações. Habilite apenas os exemplos adequados à sua plataforma:

| Integração existente | Arquivo de referência |
| --- | --- |
| Prometheus Operator | [ServiceMonitor]({{< site-asset "examples/observability/service-monitor.yaml" >}}) e [PrometheusRule]({{< site-asset "examples/observability/prometheus-rule.yaml" >}}); adapte seletores dos objetos e namespaces. |
| Prometheus standalone | Carregue [prometheus-rules.yaml]({{< site-asset "examples/observability/prometheus-rules.yaml" >}}) pelo `rule_files` existente. |
| Alertmanager | Adapte [alertmanager-routing.example.yaml]({{< site-asset "examples/observability/alertmanager-routing.example.yaml" >}}) no roteamento existente. O receiver **não tem destino e não envia nada**. |

As regras fornecidas incluem:

| Alerta | Condição de exemplo |
| --- | --- |
| `IaCStackMetricsMissing` | Targets ausentes ou todos indisponíveis, por 5 minutos. |
| `IaCStackCacheUnavailable` | Targets respondem, mas nenhum cache está disponível por 2 minutos. |
| `IaCStackReplicaDisagreement` | Réplicas reportam estados conflitantes de uma stack por 2 minutos. |
| `IaCStackApprovalWaiting` | Aprovação gerenciada atual aguarda há mais de 24 horas, por mais 5 minutos. |
| `IaCStackDriftPending` | Drift conhecido e não resolvido há mais de 1 hora, por mais 15 minutos. |

Ajuste o seletor de job, os limites e as durações `for` à operação esperada; esses valores são exemplos, não um SLA. Uma negação legítima de política não é uma falha técnica. Valide os arquivos baixados e editados antes de habilitá-los:

```bash
promtool check rules prometheus-rules.yaml
amtool check-config alertmanager-routing.example.yaml
```

Teste o roteamento com um receiver local descartável antes de conectar um canal real autorizado. Consulte as referências oficiais de [regras do Prometheus](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) e [configuração do Alertmanager](https://prometheus.io/docs/alerting/latest/configuration/). Instalação, autenticação e configuração global continuam sob responsabilidade da sua plataforma.

## Exibir drift no Argo CD (opcional)

O Argo **CD** pode mostrar a saúde de uma `IaCStack` que ele gerencia diretamente como parte de uma Application. Argo **Workflows** continua executando a pipeline. Não é preciso alterar o controller, o CRD ou o contrato do workflow para consumir o status que já existe.

No chart oficial do Argo CD, acrescente a chave abaixo em `configs.cm` dos values da sua instalação. Se você gerencia o ConfigMap diretamente, coloque a mesma chave e o script em `data` do `argocd-cm`, no namespace do Argo CD. Mescle com a configuração existente: o check vale para todas as IaCStacks observadas por essa instância.

```yaml
configs:
  cm:
    resource.customizations.health.iacstack.io_IaCStack: |
      local status = obj.status or {}
      local spec = obj.spec or {}
      local meta = obj.metadata or {}
      if status.driftPending == true then
        return {status = "Degraded", message = "IaCStack drift detected; reconciliation pending"}
      end
      if spec.suspend == true then
        return {status = "Suspended", message = "IaCStack reconciliation is suspended"}
      end
      if meta.generation ~= nil and status.observedGeneration ~= meta.generation then
        return {status = "Progressing", message = "Waiting for IaCStack reconciliation"}
      end
      local conditions = status.conditions or {}
      for i = 1, #conditions do
        local condition = conditions[i]
        if condition.status == "True" then
          if condition.type == "Ready" then
            return {status = "Healthy", message = "IaCStack is ready"}
          elseif condition.type == "Failed" or condition.type == "ReconcileBlocked" then
            return {status = "Degraded", message = "IaCStack reconciliation failed or was blocked; inspect stack status"}
          elseif condition.type == "Destroyed" then
            return {status = "Healthy", message = "IaCStack teardown is complete"}
          end
        end
      end
      return {status = "Progressing", message = "Waiting for IaCStack reconciliation"}
```

`status.driftPending: true` significa que o workflow reportou uma divergência ainda pendente. `status.execution.trigger: DriftCheck` só indica a origem da execução, não prova que achou drift. Um campo ausente também não comprova ausência de drift. O exemplo ainda mostra falhas ou bloqueios como `Degraded`, com outra mensagem.

Para verificar, espere a stack ficar `Healthy` e altere apenas o recurso gerenciado em um lab descartável. Use um workflow que reporte drift e deixe a correção pendente para dar tempo de observar a mudança. Compare a mensagem do recurso no painel com:

```bash
kubectl -n NAMESPACE get iacstack NOME -o jsonpath='{.status.driftPending}{"\n"}'
```

Com o manifesto intacto, o esperado é **Synced + Degraded**. Depois da correção e de um resultado `Ready`, o status volta a `Healthy`. O check não executa apply nem dispara sync por si só. Como a saúde pode afetar sync waves, teste primeiro numa Application isolada. Drift corrigido imediatamente pode não ficar visível no painel.

[Health checks do Argo CD](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/#custom-health-checks)

[Diagnóstico e solução de problemas]({{< relref "/docs/operations/troubleshooting" >}}) · [Interface do Argo Workflows]({{< relref "/docs/operations/argo-ui" >}})

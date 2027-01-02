---
title: Sua frota no Grafana
description: Importe o dashboard e descubra quais stacks precisam de atenção.
keywords: ["visibilidade", "observabilidade", "painel", "dashboard"]
weight: 35
---

Já tem IaC Stack, Prometheus e Grafana? Importe o dashboard de referência e acompanhe saúde, esperas, drift e decisões de política sem abrir cada stack. A instalação padrão do Controller continua independente dessas ferramentas.

{{< fleet-observability-flow >}}

## Antes de começar

Use o Controller **v0.9.2**, Prometheus e Grafana já instalados e pelo menos uma IaCStack observada. O Prometheus precisa alcançar os Pods do Controller e ter permissão de descoberta no namespace deles. O backend do Grafana precisa alcançar o Prometheus. Estes passos conectam as ferramentas que você já opera; o chart do Controller não instala nenhuma delas.

## 1. Conecte o Prometheus

Colete **cada Pod do Controller** em `/metrics`, porta `8080`. A release Helm de referência `iacstack-controller`, em `platform-system`, fornece o Service interno `iacstack-controller-metrics`, porta nomeada `metrics`. Adapte nomes e seletores à sua instalação; não exponha as métricas publicamente.

Com Prometheus Operator, baixe o [ServiceMonitor]({{< site-asset "examples/observability/service-monitor.yaml" >}}), adapte namespace, labels e seletores da release aos seletores do seu recurso Prometheus e aplique o arquivo editado:

```bash
kubectl apply -f service-monitor.yaml
```

Sem o Operator, acrescente este **job de coleta** à configuração existente do Prometheus. Ele descobre os endpoints dos Pods, incluindo as duas réplicas do Controller. Adapte namespace e label da release; conceda ao coletor existente somente as permissões de descoberta de Pods necessárias.

```yaml
# Acrescente a scrape_configs na configuração existente do Prometheus.
- job_name: iacstack-controller
  honor_labels: true
  metrics_path: /metrics
  kubernetes_sd_configs:
    - role: pod
      namespaces:
        names: [platform-system]
  relabel_configs:
    - source_labels: [__meta_kubernetes_pod_label_app]
      regex: iacstack-controller
      action: keep
    - source_labels: [__meta_kubernetes_pod_label_app_kubernetes_io_instance]
      regex: iacstack-controller
      action: keep
    - source_labels: [__meta_kubernetes_pod_container_port_name]
      regex: metrics
      action: keep
```

Preserve `job`, `instance` e o `namespace` exportado pela stack (`honor_labels: true`; `honorLabels: true` no ServiceMonitor). No Prometheus, abra **Status → Targets** e confirme os endpoints do Controller em **UP**. Com uma stack observada, consulte `iacstack_stack_state{job="iacstack-controller"}`: espere uma série por stack e réplica observada. Investigue um resultado vazio antes de importar o dashboard. Veja a [descoberta Kubernetes do Prometheus](https://prometheus.io/docs/prometheus/latest/configuration/configuration/#kubernetes_sd_config).

## 2. Conecte o Grafana e importe

No Grafana, abra **Connections → Data sources → Add data source → Prometheus**. Informe a URL interna do seu Prometheus, por exemplo `http://prometheus.monitoring.svc.cluster.local:9090` **somente se esse for o seu Service**. O endereço precisa ser acessível pelo **backend do Grafana**; `localhost` apontaria para o próprio ambiente do Grafana. Mantenha autenticação/TLS exigidos pela sua plataforma e use **Save & test**. Veja o [guia oficial do datasource Prometheus](https://grafana.com/docs/grafana/latest/datasources/prometheus/configure/).

[Baixe o JSON completo do dashboard]({{< site-asset "examples/observability/grafana-dashboard.json" >}}). Escolha **Dashboards → New → Import**, envie o arquivo e selecione esse datasource. Não requer plugin adicional nem URL fixa de datasource.

Selecione o **job do Controller**, namespace e stack. O filtro Cluster é opcional: deixe **All** se o coletor não fornece esse label.

### Símbolo no cabeçalho {#header-symbol}

O cabeçalho **Text** nativo (painel **1**, modo HTML) inclui o símbolo aprovado pela [URL HTTPS pública do repositório](https://raw.githubusercontent.com/iacstack/iac-stack-controller/main/examples/observability/assets/iacstack-controller-symbol.svg). O título **IaC Stack Controller** e a descrição são texto independente e continuam visíveis se a imagem estiver indisponível.

Numa instalação interna, sirva o [mesmo SVG]({{< site-asset "examples/observability/assets/iacstack-controller-symbol.svg" >}}) numa URL HTTPS autorizada e acessível pelo **navegador**. Altere somente `<img src="…">` em painel `1` → `options.content`. O [HTML completo do cabeçalho]({{< site-asset "examples/observability/header-with-image.html" >}}) também está disponível. Remova o elemento `<img>` para manter somente o título. Não exige mudança no servidor, tema, plugins ou sanitização do Grafana; não coloque credenciais na URL.

![Dashboard de frota IaC Stack Controller com cabeçalho integrado]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*captura do Grafana com dados de laboratório registrados e nomes demonstrativos; não é telemetria ao vivo nem uma nova execução em cloud.*

## 3. Da visão geral à causa

Clique em **Failed stacks**, **Stacks awaiting approval** ou outro card de estado para abrir a tabela correspondente, ou use **View**. Os filtros de namespace e stack são preservados; os totais da visão geral mantêm esse escopo. **DriftDetected** usa `iacstack_drift_detected` na v0.9.2. Uma Stack pode aguardar aprovação e ter drift. Sua linha conserva o State real.

| Leia nesta ordem | O que fazer |
| --- | --- |
| Saúde e qualidade dos dados | Confirme cache disponível antes de interpretar zero. Desconhecido ou obsoleto não significa saudável. |
| Tabela por stack | Clique num card ou use View; veja Stack, Namespace, State, drift conhecido e condição/motivo reportados. |
| Fila e performance | Veja execuções, esperas e retries. A duração inclui aprovação humana. |
| Governança | Veja Allow (`AutoApply` no contrato), RequireApproval ou Deny somente quando vinculados à tentativa atual. Diagnóstico não autoriza apply. |

```bash
kubectl iacstack list -A
kubectl iacstack status MINHA_STACK -n MEU_NAMESPACE -o json
```

O dashboard é somente leitura. As permissões do datasource são independentes do RBAC Kubernetes; separe o acesso conforme os domínios da sua plataforma. Réplicas são deduplicadas, e divergência de estado aparece como desconhecido. Uma série ausente de drift ou checagem continua desconhecida. **Unavailable scopes** conta escopos de coleta cluster/job sem leitura, não stacks invisíveis. Zero na flag é **No drift reported**, sem provar convergência atual; **Idle / OnDemand** é distinto de Ready.

## Alertas são opcionais

Adapte as [regras Prometheus]({{< site-asset "examples/observability/prometheus-rules.yaml" >}}) ou o [PrometheusRule]({{< site-asset "examples/observability/prometheus-rule.yaml" >}}). Os limites são exemplos; o [roteamento Alertmanager]({{< site-asset "examples/observability/alertmanager-routing.example.yaml" >}}) não tem destinatário e não envia nada. Teste primeiro com um receiver local descartável antes de conectar canais autorizados.

[Métricas e limites operacionais]({{< relref "/docs/operations/observability" >}}) · [Investigar uma stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}})

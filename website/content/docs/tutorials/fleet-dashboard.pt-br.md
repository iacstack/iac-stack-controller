---
title: Sua frota no Grafana
description: Importe o dashboard e descubra quais stacks precisam de atenção.
weight: 35
---

Já tem IaC Stack, Prometheus e Grafana? Importe o dashboard de referência e acompanhe saúde, esperas, drift e decisões de política sem abrir cada stack. A instalação padrão do Controller continua independente dessas ferramentas.

{{< fleet-observability-flow >}}

## 1. Colete as métricas

Configure seu Prometheus para coletar **cada Pod** do Controller em `/metrics`, porta `8080`. Preserve os labels `job`, `instance` e o `namespace` exportado pela stack (`honor_labels: true`). Com Prometheus Operator, adapte o [ServiceMonitor completo]({{< site-asset "examples/observability/service-monitor.yaml" >}}) aos namespaces, release e seletores da sua instalação. O Service é interno; não publique o endpoint na internet.

## 2. Importe o dashboard

[Baixe o JSON completo]({{< site-asset "examples/observability/grafana-dashboard.json" >}}). No Grafana, escolha **Dashboards → New → Import**, envie o arquivo e selecione seu datasource Prometheus. Não requer plugin adicional nem URL fixa de datasource.

Selecione o **job do Controller**, namespace e stack. O filtro Cluster é opcional: deixe **All** se o coletor não fornece esse label.

### Símbolo opcional no cabeçalho {#header-symbol}

O JSON padrão usa um cabeçalho Text nativo só com texto, mantendo **IaC Stack Controller**, **Fleet operations** e a descrição independentes de imagem. O [SVG versionado]({{< site-asset "examples/observability/assets/iacstack-controller-symbol.svg" >}}) opcional tem a URL HTTPS final `https://iacstack.io/examples/observability/assets/iacstack-controller-symbol.svg`; a disponibilidade depende do merge e da publicação do site.

Para habilitar o símbolo, edite o painel **Text** do cabeçalho (ID **1**, modo HTML) e copie o [HTML opcional do cabeçalho]({{< site-asset "examples/observability/header-with-image.html" >}}) para seu conteúdo quando a URL da imagem estiver disponível. No JSON, esse campo é `panels` → a entrada com `id: 1` → `options.content`; altere somente a URL em `<img src="…">` nesse HTML. O conteúdo padrão não tem tag `<img>`. Você pode servir o mesmo SVG por repositório próprio/intranet com HTTPS autorizado ou por uma URL HTTPS já servida no mesmo origin da página do Grafana, acessível ao **navegador**. O título continua visível se a imagem opcional falhar; mantenha o conteúdo padrão para omiti-la. Não exige configuração do servidor Grafana, CSS/tema global, plugin adicional ou desabilitar sanitização; não coloque credenciais na URL.

![Dashboard de frota IaC Stack Controller com cabeçalho integrado]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*captura do Grafana com dados de laboratório registrados e nomes demonstrativos; não é telemetria ao vivo nem uma nova execução em cloud.*

## 3. Da visão geral à causa

Clique em **Failed stacks**, **Stacks awaiting approval** ou outro card de estado para abrir a tabela correspondente, ou use **View**. Os filtros de namespace e stack são preservados; os totais da visão geral mantêm esse escopo. **Drifted** usa a flag de drift: a mesma stack pode aguardar aprovação e ter drift. Sua linha conserva o State real.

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

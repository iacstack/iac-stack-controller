---
title: Your fleet in Grafana
description: Import the dashboard and find stacks that need attention.
keywords: ["visibility", "observability", "dashboard"]
weight: 35
---

Already use IaC Stack, Prometheus and Grafana? Import the reference dashboard to see health, waits, drift and policy diagnostics across your fleet. The Controller's default installation remains independent of these tools.

{{< fleet-observability-flow >}}

## Before you start

Use Controller **v0.9.2**, an existing Prometheus and Grafana, and at least one watched IaCStack. Prometheus needs network access to the Controller Pods and Kubernetes discovery permission in their namespace. Grafana's backend must reach Prometheus. These steps connect the tools you already operate; the Controller chart installs neither tool.

## 1. Connect Prometheus

Collect **each Controller Pod** at `/metrics`, port `8080`. The reference Helm release `iacstack-controller` in `platform-system` provides the internal Service `iacstack-controller-metrics`, named port `metrics`. Adapt names and selectors for your installation; do not expose metrics publicly.

With Prometheus Operator, download the [ServiceMonitor]({{< site-asset "examples/observability/service-monitor.yaml" >}}), adapt its namespace, labels and release selectors to the selectors of your Prometheus resource, then apply your edited file:

```bash
kubectl apply -f service-monitor.yaml
```

Without the Operator, add this **scrape job** to your existing Prometheus configuration. It discovers Pod endpoints, including both Controller replicas. Adapt the namespace and release label; grant the existing collector only the Pod discovery permissions it needs.

```yaml
# Add to scrape_configs in your existing Prometheus configuration.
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

Preserve `job`, `instance` and the stack's exported `namespace` label (`honor_labels: true`; `honorLabels: true` in ServiceMonitor). In Prometheus, open **Status → Targets** and confirm the Controller endpoints are **UP**. Once a watched stack exists, run `iacstack_stack_state{job="iacstack-controller"}` in the query view: expect a series per observed stack and replica. An empty result needs investigation before importing the dashboard. See [Prometheus Kubernetes discovery](https://prometheus.io/docs/prometheus/latest/configuration/configuration/#kubernetes_sd_config).

## 2. Connect Grafana and import

In Grafana, open **Connections → Data sources → Add data source → Prometheus**. Set the Prometheus server URL to your existing internal endpoint, for example `http://prometheus.monitoring.svc.cluster.local:9090` **only if that is your Service**. This address must be reachable from the **Grafana backend**; `localhost` would refer to Grafana's own environment. Keep the authentication/TLS settings required by your platform and choose **Save & test**. See [Grafana's Prometheus datasource guide](https://grafana.com/docs/grafana/latest/datasources/prometheus/configure/).

[Download the complete dashboard JSON]({{< site-asset "examples/observability/grafana-dashboard.json" >}}). Choose **Dashboards → New → Import**, upload the file and select that datasource. No additional plugin or fixed datasource URL is required.

Select the **Controller job**, namespace and stack. Cluster is optional: leave **All** when the collector has no cluster label.

### Header symbol {#header-symbol}

The native **Text** header (panel **1**, HTML mode) includes the approved symbol from the [public HTTPS repository URL](https://raw.githubusercontent.com/iacstack/iac-stack-controller/main/examples/observability/assets/iacstack-controller-symbol.svg). The **IaC Stack Controller** title and description are independent text and remain visible if the image is unavailable.

For an internal installation, serve the [same SVG]({{< site-asset "examples/observability/assets/iacstack-controller-symbol.svg" >}}) at an authorized HTTPS URL reachable by the **browser**, then change only `<img src="…">` in panel `1` → `options.content`. The [complete header HTML]({{< site-asset "examples/observability/header-with-image.html" >}}) is available separately. Remove the `<img>` element to keep only the title. No Grafana server, theme, plugin or sanitization change is needed; do not put credentials in the URL.

![IaC Stack Controller fleet dashboard with the integrated header]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*Grafana screenshot with recorded laboratory data and demonstration names; not live telemetry or a new cloud run.*

## 3. Go from overview to cause

Click **Failed stacks**, **Stacks awaiting approval** or another state card to open its matching table, or choose **View**. Namespace and stack filters stay selected; overview counts keep that scope. **DriftDetected** uses `iacstack_drift_detected` in v0.9.2. A Stack can be waiting for approval and have drift. Its table row keeps the real State.

| Read in this order | What to do |
| --- | --- |
| Health and data quality | Confirm the cache is readable before interpreting zero. Unknown or outdated does not mean healthy. |
| Per-stack table | Click a card or choose View; inspect Stack, Namespace, State, known drift and reported condition/reason. |
| Queue and performance | Inspect attempts, waits and retries. Duration includes human approval time. |
| Governance | Inspect Allow (`AutoApply` on the contract), RequireApproval or Deny only when bound to the current attempt. Diagnostics never authorize apply. |

```bash
kubectl iacstack list -A
kubectl iacstack status MY_STACK -n MY_NAMESPACE -o json
```

The dashboard is read-only. Datasource access is separate from Kubernetes RBAC; separate access by your platform's trust domains. Replica snapshots are deduplicated and conflicting states appear as unknown. Missing drift or check-time series remain unknown. **Unavailable scopes** counts unreadable cluster/job collection scopes, not unseen stacks. A zero drift flag is **No drift reported**, not proof of current convergence; **Idle / OnDemand** is distinct from Ready.

## Alerts are optional

Adapt [Prometheus rules]({{< site-asset "examples/observability/prometheus-rules.yaml" >}}) or the [PrometheusRule]({{< site-asset "examples/observability/prometheus-rule.yaml" >}}). Thresholds are examples; the [Alertmanager routing skeleton]({{< site-asset "examples/observability/alertmanager-routing.example.yaml" >}}) has no destination and sends nothing. Test with a disposable local receiver before connecting authorized real channels.

[Metrics and operational limits]({{< relref "/docs/operations/observability" >}}) · [Investigate one stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}})

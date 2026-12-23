---
title: Your fleet in Grafana
description: Import the dashboard and find stacks that need attention.
weight: 35
---

Already use IaC Stack, Prometheus and Grafana? Import the reference dashboard to see health, waits, drift and policy diagnostics across your fleet. The Controller's default installation remains independent of these tools.

{{< fleet-observability-flow >}}

## 1. Collect metrics

Configure Prometheus to scrape **each Controller Pod** at `/metrics`, port `8080`. Preserve `job`, `instance` and the stack's exported `namespace` label (`honor_labels: true`). With Prometheus Operator, adapt the [complete ServiceMonitor]({{< site-asset "examples/observability/service-monitor.yaml" >}}) to your namespaces, release and selectors. The Service is internal; do not expose the endpoint publicly.

## 2. Import the dashboard

[Download the complete JSON]({{< site-asset "examples/observability/grafana-dashboard.json" >}}). In Grafana, choose **Dashboards → New → Import**, upload the file and select your Prometheus datasource. No additional plugin or fixed datasource URL is required.

Select the **Controller job**, namespace and stack. Cluster is optional: leave **All** when the collector has no cluster label.

## 3. Go from overview to cause

Click **Failed**, **Waiting approval** or another state card to open its matching table, or choose **View**. Namespace and stack filters stay selected; overview counts keep that scope. **Drifted** uses the drift flag, so the same stack can be waiting for approval and have drift. Its table row keeps the real State.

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

The dashboard is read-only. Datasource access is separate from Kubernetes RBAC; separate access by your platform's trust domains. Replica snapshots are deduplicated and conflicting states appear as unknown. Missing drift or check-time series remain unknown.

## Alerts are optional

Adapt [Prometheus rules]({{< site-asset "examples/observability/prometheus-rules.yaml" >}}) or the [PrometheusRule]({{< site-asset "examples/observability/prometheus-rule.yaml" >}}). Thresholds are examples; the [Alertmanager routing skeleton]({{< site-asset "examples/observability/alertmanager-routing.example.yaml" >}}) has no destination and sends nothing. Test with a disposable local receiver before connecting authorized real channels.

[Metrics and operational limits]({{< relref "/docs/operations/observability" >}}) · [Investigate one stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}})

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

### Optional header symbol {#header-symbol}

The default JSON uses a text-only native Text header, keeping **IaC Stack Controller**, **Fleet operations** and its description independent of images. The optional [versioned SVG]({{< site-asset "examples/observability/assets/iacstack-controller-symbol.svg" >}}) has the final HTTPS URL `https://iacstack.io/examples/observability/assets/iacstack-controller-symbol.svg`; availability is pending merge and site publication.

To enable the symbol, edit the header **Text** panel (ID **1**, HTML mode) and copy the [optional header HTML]({{< site-asset "examples/observability/header-with-image.html" >}}) into its content once your image URL is available. In the dashboard JSON, this is `panels` → the entry with `id: 1` → `options.content`; change only the `<img src="…">` URL in that HTML. The default content has no `<img>` tag. You can serve the same SVG from your own authorized repository/intranet HTTPS endpoint or an existing HTTPS URL on the Grafana page's origin, reachable by the **browser**. The text title remains visible if the optional image fails; keep the default content to omit the image. No Grafana server configuration, global CSS/theme, additional plugin or disabled sanitization is required; do not put credentials in the URL.

![IaC Stack Controller fleet dashboard with the integrated header]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*Grafana screenshot with recorded laboratory data and demonstration names; not live telemetry or a new cloud run.*

## 3. Go from overview to cause

Click **Failed stacks**, **Stacks awaiting approval** or another state card to open its matching table, or choose **View**. Namespace and stack filters stay selected; overview counts keep that scope. **Drifted** uses the drift flag, so the same stack can be waiting for approval and have drift. Its table row keeps the real State.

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

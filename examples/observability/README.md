# Fleet dashboard (opt-in)

Use your existing Prometheus-compatible datasource and Grafana. The controller exposes `/metrics`; its chart does not install an observability stack. These artifacts describe the candidate metrics contract; use the matching controller revision.

1. Scrape each controller Pod on port **8080**, path `/metrics`, with common `job` and `instance` labels (and `cluster` when collected). Keep the stack's exported `namespace` label (`honor_labels: true`). Select one controller installation's job. A shared backend may also provide a `cluster` label; it is optional.
2. Import [grafana-dashboard.json](grafana-dashboard.json) in Grafana, then select the Prometheus datasource, controller job and namespace. No external plugin, logo request, script or fixed datasource URL is required.
3. Start with data quality and fleet state. Click a state card to open its matching table rows, or choose **View**. Native relative links follow Grafana's configured base path and preserve namespace and stack filters; overview counts retain that scope. **Drifted** filters the independent drift flag, so a row can keep State `approval` while also appearing in Drifted. Then inspect queue/performance and policy diagnostics. Investigate a row through `kubectl iacstack status STACK -n NAMESPACE -o json`. The dashboard never runs or approves a workflow.

## Choose the optional collection and alert path

| Existing platform | Files |
| --- | --- |
| Prometheus Operator | Adapt [service-monitor.yaml](service-monitor.yaml) and [prometheus-rule.yaml](prometheus-rule.yaml) to its object selectors and namespaces. Requires the Operator CRDs. |
| Standalone Prometheus | Add per-Pod scrape targets and load [prometheus-rules.yaml](prometheus-rules.yaml) through `rule_files`. |
| Existing Alertmanager | Adapt [alertmanager-routing.example.yaml](alertmanager-routing.example.yaml). Its receiver deliberately has no destination and sends nothing. |

The rules' `job="iacstack-controller"` matches the reference Helm release's ServiceMonitor `jobLabel`. Change it consistently for another release/job. Thresholds and `for` durations are examples, not a product SLA. Denials are legitimate policy outcomes; retry pressure is aggregate, not a count of consecutive failures. Execution duration includes human waiting. Cron latency covers eligible reservations, not every skipped slot. Validate your edits with `promtool check rules` and `amtool check-config` before enabling them. Test notifications with a disposable local receiver before connecting any authorized real channel.

## Scope, freshness and high availability

Snapshots filter unreadable caches/down scrape targets, then use `max` per cluster/job/namespace/stack. Conflicting replica states become **unknown** and have their own panel/alert. Do not sum replicas' per-stack gauges. Scope coverage requires a readable replica in every selected cluster/job; current targets and scopes seen in the previous 24 hours define coverage. Observed counts can be partial when another selected scope is unavailable, and zero fallback requires all those selected scopes to be readable. State totals only fall back to zero when collection is known readable; missing data is not a healthy empty fleet. Conditions can be reported but old; the table marks unknown/stale data and does not invent drift or check timestamps.

`AutoApply` is the existing policy wire name for an Allow decision. The policy gauge requires matching stack, generation, attempt and Workflow UID. Unknown means unavailable/unbound/stale/conflicting evidence, not a technical error. Existing contract-error counters describe proven technical errors. All decisions are diagnostic and confer no approval, authorization or claim.

Managed approval age starts at the first persisted observation of that exact gate (`status.execution.approvalWaitStartedAt`), not the attempt's scheduling or an earlier generic wait. Old waits without that timestamp stay unknown. The dashboard conservatively uses the newest replica timestamp. Counters/histograms are process-local observations after committed status changes, reset on restart, can miss transitions around failures and are not an exactly-once audit log.

RunRequest diagnostics are cache-only retained-record counts (`iacstack_run_requests{namespace,phase}`), with a separate availability signal. They are not event-throughput counters. Terminal records remain counted until the configured retention removes them; an empty cluster-wide request cache has no namespace series. Queue age is the oldest known creation time of Pending/WaitingForDependencies/WaitingForExecution requests, not an execution deadline.

Do not expose the metrics endpoint publicly. Restrict scrape network access, and use authentication/TLS supplied by your environment. [network-policy.yaml](network-policy.yaml) is optional defense in depth and requires an enforcing CNI and selectors adapted to your authorized collector. Grafana/datasource permissions do not inherit Kubernetes namespace RBAC; separate datasources/access for separate trust domains. Metrics contain no inputs, plan, state, findings or approver identity.

See the [technical metric contract](../../docs/observability-contract.md). Real Grafana/Prometheus, scale, restart and upgrade qualification is recorded separately; static and unit checks alone do not establish that acceptance.

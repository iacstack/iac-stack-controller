# Controller metrics and optional traces

The existing metrics endpoint exposes fleet-level operational signals without adding
a Kubernetes watch or another API read on the reconciliation path:

- `iacstack_waiting_executions{kind="approval|workflow"}` counts current
  unsuspended executions in the persisted waiting phase. `approval` means
  that the managed approval gate is `Pending` and awaiting the initial human
  decision, like `kubectl iacstack list --state approval`. An invalid or changed
  approval record, an Argo-native wait, or another wait stays `workflow`.
- `time() - iacstack_oldest_wait_timestamp_seconds{kind="approval"}` shows the age
  of the oldest **observed waiting condition**, not the exact age of an Argo node.
  The timestamp is absent if none is known. Check
  `iacstack_resource_health_available` before interpreting the fleet gauges.
- `increase(iacstack_executions_total{phase="Failed"}[30m])` counts failed terminal
  attempts, including retries. It is not a count of distinct failed stacks.
- `iacstack_cron_reservation_delay_seconds` records the time from the eligible
  cron slot to the persisted attempt reservation, not time to start in Argo.
  It does not count missed/skipped slots, interval checks, or on-demand requests.
  This histogram is process-local; it is not an audit trail. Histograms and
  counters emit only after the status update succeeds.

These new series do not label stacks, Workflows, namespaces, or request IDs.
Existing per-stack metrics are unchanged; use them only where that cardinality
fits your monitoring budget. Scrape one elected controller for fleet counts
or deduplicate replica series at query time.

## Optional OpenTelemetry

Tracing is off by default. The controller does not open a listener, contact a
collector, or read standard OTel endpoint variables to activate tracing. Opt in
by adding the following environment variable to the controller Deployment
through your GitOps overlay or Helm post-renderer:

```yaml
env:
  - name: IACSTACK_OTLP_TRACES_ENDPOINT
    value: https://otel-collector.example:4318/v1/traces
```

Use a trusted collector and a network policy appropriate for your environment.
Plain HTTP is accepted only for a literal loopback IP, such as a co-located
collector sidecar. The URL must not include credentials or query parameters.
The exporter does not follow redirects or use the ambient HTTP proxy. It does
not forward ambient OTLP headers or OpenTelemetry resource attributes.

The controller samples roughly 10% of root reconciliation invocations and
exports them in a bounded background queue. The span has a bounded outcome;
the sampled trace ID is included in existing controller logs, which separately
provide the applicable Workflow reference. Spans contain no object names,
authorization material, error bodies, Terraform state, plan, or script output.
Collector failures do not gate reconciliation. These traces cover the
controller's decision only; there is no distributed trace propagation into
Argo Workflows or the workload.

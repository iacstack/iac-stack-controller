---
title: Observability
description: Monitor stack conditions, controller logs, execution metrics, and drift.
weight: 15
---

Use the Kubernetes API to check a stack's current state, logs to investigate decisions and failures, and metrics to monitor stacks over time.

| Signal | Where to look | What it tells you |
| --- | --- | --- |
| Status and events | `kubectl describe iacstack`, `kubectl get iacstack -o yaml` | Which generation did the controller observe? Which attempt is recorded? Why is reconciliation waiting, blocked, or failed? |
| Controller JSON logs | IaC Stack Controller Pod stdout | What happened during reconciliation, execution registration, or authorization? Correlate by stack and namespace, and by `workflow` or `intentHash` when present. |
| Pipeline logs and artifacts | Argo UI or Workflow Pods | What did Terraform or OpenTofu, the backend, or the policy step report? |
| Metrics | `GET /metrics` on the controller, port `8080` | How many attempts are active? Which stacks have outstanding drift? How long do attempts take? |

To trace one stack across these signals, use the [troubleshooting guide]({{< relref "/docs/operations/troubleshooting" >}}).


For one affected stack, start with [`kubectl iacstack status`]({{< relref "/docs/operations/troubleshooting#stack-status" >}}).
## Fleet dashboard (optional)

Follow the [short import guide]({{< relref "/docs/tutorials/fleet-dashboard" >}}) to use the complete dashboard with your Grafana and Prometheus. Stale data, missing data and replica disagreement are not shown as success. The default installation remains independent of these tools.

Click a state card or choose **View** to inspect matching table rows while preserving namespace and stack filters. Drift is an independent flag; a stack awaiting approval can also appear in Drifted.

New signals `iacstack_stack_state`, `iacstack_policy_decision` and `iacstack_approval_wait_start_timestamp_seconds` show current classification, bound policy diagnostics and observed managed-wait start. `iacstack_policy_decisions_total` counts observed transitions, not scrapes. Individual requests use `iacstack_run_requests{namespace,phase}`, separate cache availability and oldest known pending creation time; retention changes those totals. Policy decisions and request submission do not confer authorization.

[Download the dashboard JSON]({{< site-asset "examples/observability/grafana-dashboard.json" >}}), open **Dashboards → New → Import** and choose your Prometheus datasource, Controller job and namespace. Its default header is text-only. To add the optional [symbol]({{< site-asset "examples/observability/assets/iacstack-controller-symbol.svg" >}}), copy the [header HTML]({{< site-asset "examples/observability/header-with-image.html" >}}) into native Text panel **1**, JSON `options.content`, and set its `<img src="…">` to an authorized browser-accessible HTTPS repository/intranet or same-origin URL. The text title survives a missing image; no Grafana server/theme/plugin or sanitization change is needed. See [the import guide]({{< relref "/docs/tutorials/fleet-dashboard#header-symbol" >}}) for the final URL, publication status and recorded-lab screenshot.

## Check metrics and process health

To inspect one replica locally, forward the Deployment ports.

```bash
kubectl -n platform-system port-forward deployment/iacstack-controller 18080:8080 18081:8081
```

In a second terminal:

```bash
curl -fsS http://127.0.0.1:18080/metrics | grep '^iacstack_'
curl -fsS http://127.0.0.1:18081/healthz
curl -fsS http://127.0.0.1:18081/readyz
```

The probes report process health. To verify stack convergence, check the generation and conditions on the CR. Some counters appear after the process observes the first matching transition.

| Controller metrics | What they measure |
| --- | --- |
| `iacstack_condition`, `iacstack_execution_phase` | Persisted condition and phase by stack. The current series has a value of 1. |
| `iacstack_execution_active`, `iacstack_suspended`, `iacstack_observed_generation_current` | An unfinished recorded attempt, a suspended stack, and status for the current generation. Confirm Pod activity in Argo. |
| `iacstack_drift_pending`, `iacstack_last_drift_timestamp_seconds` | Reported drift without confirmed convergence and the last detection time. A missing drift series means the state is unknown. |
| `iacstack_last_check_timestamp_seconds`, `iacstack_last_success_timestamp_seconds`, `iacstack_execution_scheduled_timestamp_seconds`, `iacstack_retry_attempts` | Last completed attempt, last `Ready` result, scheduling time for the recorded attempt, and its retry number. |
| `iacstack_active_executions`, `iacstack_blocked_executions`, `iacstack_resource_health_available` | Cache totals for unfinished attempts and stacks with `ReconcileBlocked` on the current generation, plus cache read availability. |
| `iacstack_executions_total`, `iacstack_contract_errors_total`, `iacstack_drift_detected_total`, `iacstack_retries_total`, `iacstack_authorization_requests_total` | Local counters for persisted transitions observed by the process. The authorization counter records observed grants, and counters reset with the process. |
| `iacstack_execution_duration_seconds` | Histogram from scheduling through completion, including approval waits. |

## Integrate with your platform

Configure Prometheus or a compatible collector to scrape `/metrics` on port `8080` of each controller Pod. Use Pod discovery or a `ServiceMonitor` with a Service and an existing Prometheus Operator installation. The base installation provides the endpoint, JSON logs on stdout, and Events in the Kubernetes API. Configure collection, retention, dashboards, and alerts in your platform.

Per-stack gauges have `namespace` and `stack` labels. The examples below filter to replicas with a readable cache and use `max` to avoid counting the same stack twice. They assume the scrape preserves shared `job` and `instance` labels across the controller metrics. Scope queries to the installation's cluster and job when the backend receives metrics from several clusters.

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

To alert on long-running attempts, compute age from the scheduling timestamp only while `iacstack_execution_active` is 1. Choose a threshold that accounts for expected approval times. To investigate internal errors without a persisted status change, check the controller logs and controller-runtime reconciliation metrics. Use the CR condition and Workflow to confirm incidents when the replicas temporarily disagree.

Collect logs from controller and runner Pods in your cluster log backend and preserve namespace and Pod name at ingestion. The controller defaults to the `info` level. To investigate a contract or reconciliation issue, temporarily set `--zap-log-level=debug` in the Deployment through the mechanism that manages your installation, then restore `info`.

## Show drift in Argo CD (optional)

Argo **CD** can display the health of an `IaCStack` it manages directly as part of an Application. Argo **Workflows** still runs the pipeline. Reading the existing status requires no changes to the controller, CRD, or workflow contract.

Add this key under `configs.cm` in the official Argo CD chart values. If you manage the ConfigMap directly, put the same key and script under `data` in `argocd-cm`, in the Argo CD namespace. Merge it into your existing configuration: this check applies to all IaCStacks tracked by that Argo CD instance.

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

`status.driftPending: true` means the workflow reported unresolved drift. `status.execution.trigger: DriftCheck` identifies what started a run, not what it found. An absent flag does not prove there is no drift. The example also marks failures and blocks as `Degraded`, with a different message.

To verify, wait for a `Healthy` stack and change only its managed resource in a disposable lab. Use a workflow that reports drift and leaves the correction pending so there is time to observe it. Compare the resource message in the UI with:

```bash
kubectl -n NAMESPACE get iacstack NAME -o jsonpath='{.status.driftPending}{"\n"}'
```

With the manifest unchanged, expect **Synced + Degraded**. After remediation and a `Ready` result, health returns to `Healthy`. The check does not run apply or trigger sync on its own. Health can affect sync waves, so test it in an isolated Application first. Immediately corrected drift might not be visible in the UI.

[Argo CD custom health checks](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/#custom-health-checks)

[Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [Argo Workflows UI]({{< relref "/docs/operations/argo-ui" >}})

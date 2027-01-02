---
title: Observability
description: Monitor stack conditions, controller logs, execution metrics, and drift.
keywords: ["observability", "visibility", "monitoring"]
weight: 15
---

Use the Kubernetes API to check a stack's current state, logs to investigate decisions and failures, and metrics to monitor stacks over time.

## From the dashboard to a failed step

1. **Locate the Stack.** In the [Grafana example]({{< relref "/docs/tutorials/fleet-dashboard" >}}), `rds-transactions` has exhausted its retries. Note its cluster, namespace and name. Without Grafana, use `kubectl iacstack list -A` if authorized.
2. **Confirm the attempt.** In the correct cluster, run `kubectl iacstack status STACK -n NAMESPACE` with those values. Check the observed generation, workflow UID and next action. A missing or stale observation leaves the result unknown.
3. **Find the cause.** Use [steps and logs]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) for that run. Verify the target and state lock before retrying a potentially partial apply. For an individual operation, check its [RunRequest]({{< relref "/docs/reference/run-requests" >}}).

The controller exposes metrics, JSON logs, status and events. Your platform configures collection, retention, dashboards and alerts. Grafana is read-only. To see several clusters, collect metrics from each installation and keep their cluster labels distinct.

## Choose a signal

| Signal | Where to look | What it tells you |
| --- | --- | --- |
| Status and events | `kubectl describe iacstack`, `kubectl get iacstack -o yaml` | Which generation did the controller observe? Which attempt is recorded? Why is reconciliation waiting, blocked, or failed? |
| Controller JSON logs | IaC Stack Controller Pod stdout | What happened during reconciliation, execution registration, or authorization? Correlate by stack and namespace, and by `workflow` or `intentHash` when present. |
| Pipeline logs and artifacts | Argo UI or Workflow Pods · Tekton: PipelineRun → TaskRun → Pod | What did Terraform or OpenTofu, the backend, or the policy step report? |
| Metrics | `GET /metrics` on the controller, port `8080` | How many attempts are active? Which stacks have outstanding drift? How long do attempts take? |

**Tekton logs.** In the Quickstart, read the PipelineRun name and UID from the Stack. Replace `RUN` with the name and match the UID before looking for the TaskRun with `SUCCEEDED=False`. Use the `POD` column for the last command.

```bash
kubectl get iacstack web-stack -n iacstack-quickstart \
  -o jsonpath='{.status.execution.workflow}{" "}{.status.execution.workflowUID}{"\n"}'
kubectl get pipelinerun RUN -n tekton -o jsonpath='{.metadata.uid}{"\n"}'
kubectl get taskruns -n tekton -l tekton.dev/pipelineRun=RUN \
  -o custom-columns='TASKRUN:.metadata.name,SUCCEEDED:.status.conditions[?(@.type=="Succeeded")].status,POD:.status.podName'
kubectl logs -n tekton pod/POD --all-containers=true --prefix=true
```

If there is no Pod, use `kubectl describe taskrun TASKRUN -n tekton`. A CustomRun waiting for approval is an expected pause.

In v0.9.2, a schedule edit can preserve the plan and original execution generation. Fleet state and policy decision stay unknown while status or the Condition is stale. Once both observe the current generation, the same valid approval may show its original wait start again. Verify UID, revision and deadline on the resource. Metrics never authorize apply.

The complete [metrics contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/observability-contract.md) defines labels, freshness, replica semantics and known limits. For a guided setup, use [Your fleet in Grafana]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

## Five snapshot metrics

| Metric | Interpretation |
| --- | --- |
| `iacstack_drift_monitoring_configured` | One means a valid interval or Cron on a continuous Apply target. Zero includes valid OnDemand without monitoring. Suspension preserves configuration. Invalid or unavailable intent omits the series. |
| `iacstack_retry_eligible` | Zero means observed ineligibility. Absence leaves the answer unknown. Inspect the status reason and verify caller RBAC. |
| `iacstack_next_remediation_window_timestamp_seconds` | Unix seconds for a calculable opening during a periodic wait. Leave gaps unfilled. |
| `iacstack_execution_engine` | One series with value 1 and `engine` set to `argo`, `tekton` or `unknown` from the observed binding. |
| `iacstack_check_requests` | Retained checks by namespace and phase. A missing namespace leaves the count unknown. |

The first four use namespace and stack. Inspect `iacstack_resource_health_available` and scrape freshness. Checks use their own cache. Verify the presence of `iacstack_check_requests{phase="Unknown"}` per instance and namespace. Deduplicate replicas before aggregating. None of these signals authorize writes.

## Fleet dashboard (optional)

Follow the [short import guide]({{< relref "/docs/tutorials/fleet-dashboard" >}}) to use the complete dashboard with your Grafana and Prometheus. Stale data, missing data and replica disagreement are not shown as success. The default installation remains independent of these tools.

Click a state card or choose **View** to inspect matching table rows while preserving namespace and stack filters. Drift is an independent flag; a stack awaiting approval can also appear in DriftDetected.

New signals `iacstack_stack_state`, `iacstack_policy_decision` and `iacstack_approval_wait_start_timestamp_seconds` show current classification, bound policy diagnostics and observed managed-wait start. `iacstack_policy_decisions_total` counts observed transitions, not scrapes. Individual requests use `iacstack_run_requests{namespace,phase}`, separate cache availability and oldest known pending creation time; retention changes those totals. Policy decisions and request submission do not confer authorization.

[Download the dashboard JSON]({{< site-asset "examples/observability/grafana-dashboard.json" >}}), open **Dashboards → New → Import** and select your Prometheus datasource, Controller job and namespace. The native Text header includes the approved public symbol with an independent text title. The [integration guide]({{< relref "/docs/tutorials/fleet-dashboard#header-symbol" >}}) explains how to use an internal browser-accessible HTTPS image URL or keep only the title.

![IaC Stack fleet dashboard]({{< site-asset "images/observability/iacstack-fleet-v2-lab.png" >}})

*Approved Grafana screenshot with recorded laboratory data and demonstration names.*

## Check metrics and process health

To inspect one replica locally, forward the Deployment ports.

```bash
kubectl -n iacstack-system port-forward deployment/iacstack-controller 18080:8080 18081:8081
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
| `iacstack_drift_detected`, `iacstack_drift_observation_state` | In v0.9.2 the first series reports 1 for Detected and 0 for InSync. Unknown omits the first series. The second identifies the state. |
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
  iacstack_drift_detected
  and on (job, instance) (iacstack_resource_health_available == 1)
) == 1
```

To alert on long-running attempts, compute age from the scheduling timestamp only while `iacstack_execution_active` is 1. Choose a threshold that accounts for expected approval times. To investigate internal errors without a persisted status change, check the controller logs and controller-runtime reconciliation metrics. Use the CR condition and Workflow to confirm incidents when the replicas temporarily disagree.

Collect logs from controller and runner Pods in your cluster log backend and preserve namespace and Pod name at ingestion. The controller defaults to the `info` level. To investigate a contract or reconciliation issue, temporarily set `--zap-log-level=debug` in the Deployment through the mechanism that manages your installation, then restore `info`.

## Optional alerting

**Prometheus evaluates the rules; Alertmanager groups and routes firing alerts.** The Controller exposes metrics and does not send notifications. Enable only the examples that fit your platform:

| Existing integration | Reference file |
| --- | --- |
| Prometheus Operator | [ServiceMonitor]({{< site-asset "examples/observability/service-monitor.yaml" >}}) and [PrometheusRule]({{< site-asset "examples/observability/prometheus-rule.yaml" >}}); adapt object selectors and namespaces. |
| Standalone Prometheus | Load [prometheus-rules.yaml]({{< site-asset "examples/observability/prometheus-rules.yaml" >}}) through your existing `rule_files`. |
| Alertmanager | Adapt [alertmanager-routing.example.yaml]({{< site-asset "examples/observability/alertmanager-routing.example.yaml" >}}) in your existing routing. Its receiver has **no destination and sends nothing**. |

The supplied rules include:

| Alert | Example condition |
| --- | --- |
| `IaCStackMetricsMissing` | Targets are missing or all down, sustained for 5 minutes. |
| `IaCStackCacheUnavailable` | Responding targets have no readable cache for 2 minutes. |
| `IaCStackReplicaDisagreement` | Replicas report conflicting stack states for 2 minutes. |
| `IaCStackApprovalWaiting` | A current managed approval has waited over 24 hours, sustained for 5 minutes. |
| `IaCStackDriftPending` | Known unresolved drift is older than 1 hour, sustained for 15 minutes. |

Adjust the job selector, thresholds and `for` durations together with your operating expectations; these values are examples, not an SLA. Do not treat legitimate policy denials as technical failures. Validate downloaded, edited files before enabling them:

```bash
promtool check rules prometheus-rules.yaml
amtool check-config alertmanager-routing.example.yaml
```

Test notification routing with a disposable local receiver before connecting an authorized real channel. See the official [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) and [Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/). Installation, authentication and global configuration remain with your platform.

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

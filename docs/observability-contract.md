# Fleet observability contract

The optional [dashboard and collection/alert examples](../examples/observability/README.md) consume the controller cache and committed transitions. The base chart retains its two replicas and cluster-wide watch default, with no Prometheus/Grafana/Alertmanager dependency or CRDs installed for monitoring.

## Schedule changes and approval freshness

Version 0.8.5 requires both the selected Condition and the observed stack status to match the current generation. An earlier execution generation can remain compatible after a scheduling-only edit if its frozen definition matches. Once status catches up, the same valid pending approval can report its original wait start. Before that, report unknown fleet state and policy decision without manufacturing a wait timestamp. A revision-only change or deletion also requires new identity checks. The observation never grants permission to write. See [RFC 009](design/rfc-009-execution-identity-and-native-inputs.md#decisions).

## Additive snapshot signals

| Metric | Type and labels | Meaning |
| --- | --- | --- |
| `iacstack_stack_state` | Gauge 1; namespace, stack, state | One reported current classification: ready, running, waiting, approval, pending, suspended, drift, failed, blocked, destroyed, idle, unknown. Unknown unless condition and status observe the object's current positive generation. |
| `iacstack_policy_decision` | Gauge 1; namespace, stack, decision | AutoApply, RequireApproval, Deny or Unknown. Only allowlisted diagnostics explicitly bound to the current stack UID, compatible execution generation, exact revision annotation/deletion state, attempt sequence and Workflow UID. AutoApply corresponds to Allow on the policy side. |
| `iacstack_approval_wait_start_timestamp_seconds` | Gauge; namespace, stack | First committed observation of the exact active managed approval gate. Absent for unknown start, native generic waits, expired/replaced/closed gates or stale attempts. |
| `iacstack_run_request_health_available` | Gauge 0/1; no labels | Whether the existing request cache could be listed. A failure emits only availability=0, not false empty counts. |
| `iacstack_run_requests` | Gauge; namespace, phase | Retained records by fixed phase enum. Unset/invalid status maps to Unknown. No request-name/UID/input labels. |
| `iacstack_run_requests_oldest_pending_timestamp_seconds` | Gauge; namespace | Oldest valid creation timestamp among queued Pending, WaitingForDependencies, WaitingForExecution requests; absent when unknown/none. |

### Five development gauges

| Gauge | Labels | Observation |
| --- | --- | --- |
| `iacstack_drift_monitoring_configured` | namespace, stack | 1 for a valid periodic interval or cron on a Continuous Apply target, 0 for an unconfigured target or valid OnDemand. Suspension is independent. Invalid or unavailable intent is absent. This reads the current spec even while status is stale. |
| `iacstack_retry_eligible` | namespace, stack | The current controller projection only. 0 means ineligible, absence means no reliable current observation. No decision about caller RBAC. |
| `iacstack_next_remediation_window_timestamp_seconds` | namespace, stack | Unix seconds for a valid UTC `nextAllowedWindow` during a current periodic wait. An unknown opening is absent. A past timestamp may indicate lag. |
| `iacstack_execution_engine` | namespace, stack, engine | 1 for one of argo, tekton, unknown. Uses the observed UID-bound execution snapshot, including the legacy Argo template binding. A new alias or the installation default cannot identify the old attempt. |
| `iacstack_check_requests` | namespace, phase | Current retained CheckRequest count, bounded to Pending, Waiting, Accepted, Running, Succeeded, Failed, Blocked, Rejected, Expired, Cancelled and Unknown. Before the first receipt the phase is Pending. |

The first four share the stack informer and `iacstack_resource_health_available`. Retry and opening also require a matching observed generation, stack identity and revision. The independent CheckRequest informer is already required for reconciliation. A successful list emits all phase buckets for a fixed scope or each namespace represented by requests in global mode. A failed list omits the whole family. Treat a missing namespace as unknown, including an empty global cache. Check availability with `present_over_time(iacstack_check_requests{phase="Unknown"}[2m])` per instance and namespace together with scrape freshness. Do not borrow RunRequest availability or fill gaps with zero. Replicas report overlapping snapshots. Deduplicate fresh observations, never sum HA replicas. None of these gauges authorize writes or provide durable history.

The request phase enum is Pending, WaitingForDependencies, WaitingForExecution, Accepted, Running, Succeeded, Failed, Blocked, Rejected, Cancelled, Expired, Unknown. A namespaced empty cache emits zero for each enum value; a cluster-wide empty cache cannot invent namespaces and emits only availability=1. Gate any zero fallback on the availability metric. Retention changes counts; they do not measure total business events. No global FIFO or completion deadline follows from queue age.

Per-stack gauges have cardinality proportional to the visible fleet. Each newly added stack-state/policy metric emits one series per stack per replica; request counts are bounded by observed namespace count times the fixed phase enum. Namespaces/stacks remain the existing operational labels; request/workflow IDs, hashes, values, free text, source URLs, policy names and approver identities are never new metric labels. The collector makes one cache List per resource kind per scrape, with a two-second timeout; no API call or new watch per stack.

CLI `list` and snapshots share `internal/fleet` condition selection and state mapping. Existing CLI JSON preserves its stale condition plus `conditionCurrent: false`/unknown metadata; the new gauge explicitly classifies stale data as unknown. Idle is additive and does not mean Ready/Verified or known drift. An individual request's success/drift must not establish global stack convergence. The existing legacy metric names, labels and meanings remain unchanged.

## Controller v0.9.1 candidate

`iacstack_drift_pending` retains the remediation latch. The dashboard uses `iacstack_drift_detected{namespace,stack}` for the current signal. A validated Detected sample yields 1, InSync yields 0, and unknown or absent summaries omit the series. The historical URL filter value `drifted` retains saved links. A current Check can make `iacstack_condition` report DriftDetected over a Ready base. Higher-priority blockers and review waits retain their own condition. Use `iacstack_composition_status_writes_total{phase="DriftDetected",reason="DriftDetected"}` to count committed writes. This counter does not measure active drift.

`iacstack_retry_eligible` reports 0 for Scheduled. Policy counters retain the wire token AutoApply for permission. The [bounded reason list](../internal/summary/summary.go) includes ReadOnlyDrift, DecisionChanged and OutputReferenceChanged. See [the adoption guide](operational-status-v0.9.1.md) for precedence and migration.

## Transition signal

`iacstack_policy_decisions_total{decision}` counts bounded current-attempt diagnostic transitions after a successful status CAS, once per observed decision change/Workflow identity. It has only AutoApply, RequireApproval and Deny labels. Repeated unchanged commits and scrapes do not increment it. No Unknown-as-error counter, approval-duration histogram, arbitrary engine inference or policy-library import is added.

All transition counters are local best-effort observations. Restarts reset them; lost acknowledgments, leader changes and unobserved transitions can lose counts. Sum per-process rates for activity; do not describe them as billing/audit/exactly-once history. Persisted attempts and their evidence remain authoritative. Metrics neither approve a request nor authorize apply.

## Query and alert semantics

The importable native Grafana JSON contains complete queries. It joins availability/up on the same cluster/job/instance, deduplicates replica snapshots with max and removes conflicting states from known state totals. Unknown includes explicit unknown plus replica disagreement. Cluster selection works with an external collector label or All when absent. The scope-coverage panel requires a readable replica in every selected cluster/job, considering current scrape targets and scopes seen in the last 24 hours. Known counts remain explicitly observed/partial when another selected scope is unavailable; zero fallback requires complete selected-scope coverage. A healthy known empty fleet can show zero; missing/up=0/cache-error data must not become success or zero failures. Data retention/history belong to the collector.

Native card links and the single View selector filter table membership only after the cache/HA/conflict projection; they do not prefilter a state and hide replica disagreement. Overview counts retain namespace/stack scope. DriftDetected selects the independent known drift flag and preserves the row's actual state, including approval. Composite identity remains cluster/job/namespace/stack even when some display columns are hidden. The read-only native links resolve against Grafana's configured base URL, including a served subpath.

Standalone and Prometheus Operator rule files contain the same rules. The job selector is explicit and must match the chosen installation. Alerts are opt-in examples for missing metrics, unreadable cache, replica disagreement, managed approval over 24 hours, observed contract errors, denial rate, aggregate retry pressure, reported unresolved drift age and eligible cron reservation latency. Policy denials are information, not necessarily incidents. Human wait is not an apply-performance failure. Thresholds and observation windows are configurable references, not a universal SLA.

The Alertmanager skeleton has no actual destination. Notification routing, silences, credentials and channel authorization are platform responsibilities. Test changes against an authorized local receiver; never send a real alert merely to validate the example. A notification cannot grant execution authority.

## Checks and acceptance boundary

`python3 tests/observability/check_assets.py --query-rules /tmp/dashboard-queries.json` checks the actual importable artifact and matching rule payload. `promtool check rules` parses every substituted dashboard query and the rules; `promtool test rules tests/observability/rules.test.yaml` executes synthetic freshness, HA, missing-data and approval-age cases. `python3 tests/observability/check_drilldown.py --query-rules /tmp/drilldown-queries.json` extracts all eleven View variants from the real table expression; `drilldown.test.json` verifies exact identities, same-name stacks across namespaces, drift overlapping approval, conflicts excluded from known-state filters, and missing-target data. Go tests cover current binding, bounded labels, per-kind cache reads, managed wait timestamps and prevention of global convergence from partial requests.

These checks do not replace real Grafana datasource/import/filter/table checks, local Alertmanager delivery, a run with 100 stacks, resource/cardinality measurements, namespace/restart/exclusivity checks, or the packaged upgrade from the last supported release. Record those acceptance results against exact artifacts; do not claim qualification before they pass. EKS qualification is a separate authorized run and is not implied by Kind results.

Primary format references: [Grafana variables](https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/add-template-variables/), [Prometheus rule tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/), [Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/).

## Development · drift evidence v1

The optional gauge `iacstack_drift_observation_state{namespace,stack,state}` emits a single Detected, InSync or Unknown sample per observed stack and collector. Missing projections are absent. A pending check or stale interval interrupts current coverage. The since and last timestamp gauges require a comparable Detected interval series. Cron duration is withheld where freshness cannot be established. Never substitute scrape time or condition age.

```promql
(max by (namespace,stack) (iacstack_drift_observation_last_timestamp_seconds)
 - max by (namespace,stack) (iacstack_drift_observation_since_timestamp_seconds) > 86400)
and on (namespace,stack)
(count by (namespace,stack) (max by (namespace,stack,state) (iacstack_drift_observation_state)) == 1)
```

Scope the query to one cluster. Alert separately on missing scrapes and conflicting replicas. Compare timestamps across replicas before using durations for operational decisions.

## Namespace reads

The controller records six decision paths in the reader list duration histogram and the returned item counter. Count logical calls per operation, resource kind and result. Item counts precede local filtering and exclude failed lists. Neither measure represents wire bytes, cache watches, other clients or individual HTTP retries.

```promql
sum by (operation,resource,result) (rate(iacstack_reader_list_duration_seconds_count[5m]))
histogram_quantile(0.95, sum by (le,operation,resource) (rate(iacstack_reader_list_duration_seconds_bucket{result="success"}[5m])))
sum by (operation,resource) (rate(iacstack_reader_list_items_total[5m]))
```

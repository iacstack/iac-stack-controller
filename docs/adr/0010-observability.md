# ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/observability-contract.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/observability-contract.md); [docs/controller-telemetry.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/controller-telemetry.md)
- Related RFC/design: [docs/design/rfc-002-observability-grafana.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-002-observability-grafana.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Operators need actionable drift, approvals, execution and request health across a fleet. Requiring a specific monitoring stack raises adoption friction and invites false healthy readings when caches, replicas or evidence are incomplete.

## Options considered

- Embed Grafana/Prometheus or maintain a second historical database: extra installation and ownership dependencies.
- Report only native workflow phases: lacks normalized lifecycle and drift semantics.
- Expose normalized metrics and optional dashboards/alerts from verified observations (chosen).

## Decision

Keep Kubernetes status, events and CLI canonical; export Prometheus-format metrics and offer optional Grafana/alert examples. Distinguish configured drift monitoring from suspension and current drift, waiting windows, approval and policy state, retry eligibility, engine identity and request counts. Use current-generation/UID-bound evidence, explicit availability and unknown rather than manufacture zero/healthy/NoChanges. Do not populate high-cardinality request, secret or input labels. Keep metrics collection optional; two-replica installations deduplicate fresh overlapping snapshots rather than sum them.

## Consequences and guarantees

Prometheus, Grafana and Alertmanager remain platform-managed, not prerequisites. Metrics are observations, not authorization or durable history. Missing/stale data must be visible; keep evidence-retention under operator/native-engine policy. Default general installation watches all namespaces with two replicas, while restricted watch scopes remain available.

## Validation

Verify missing cache data, duplicate HA snapshots, unconfigured vs suspended or drift-detected stacks, namespace scoping and bounded label sets.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0007 — Delegate only evidence-bound manual retry](0007-manual-retry-and-closure.md)
- [ADR 0009 — Detect dependency impact without cascading infrastructure mutation](0009-dependency-impact-and-isolated-checks.md)
- [ADR 0011 — Keep Backstage and MCP as independent, authorized contract consumers](0011-consumer-boundaries.md)

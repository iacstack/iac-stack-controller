# ADR 0003 — Bind authorization to an exact attempt and serialize writes

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/iacstack-execution-contract.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/iacstack-execution-contract.md); [docs/design/rfc-005-007-development.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-007-development.md)
- Related RFC/design: [docs/design/rfc-005-change-windows.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-change-windows.md); [docs/design/rfc-007-tekton-engine.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-007-tekton-engine.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

An approved plan and a scheduled execution can become stale before an infrastructure write begins. Controller HA, cancellation, retries and dependency changes can race. External tools may have already written even if execution observation is lost.

## Options considered

- Trust a workflow success phase or a human approval to authorize mutation: allows stale or replaced attempts.
- Let each runner patch Stack status as its write lock: legacy-compatible but expands write privileges and complicates controller ownership.
- Reserve an attempt and enforce a controller-owned claim at the last safe point before write (chosen for managed profiles).

## Decision

Serialize active executions per stack using identity and Kubernetes resourceVersion compare-and-swap. Bind the immutable native UID, stack intent and execution snapshot, plan/review identity, integration, grant and expiry to authorization. In the managed `ControllerClaimV1` profile, `IaCStackClaim` is an immutable runner request; only the controller records the accepted claim in stack status, competing with cancellation. The creating runner checks the accepted claim and live definition immediately before first write. Retain a clearly delineated legacy handshake for compatible integrations; an alias using no authorization handshake cannot be assumed to provide the managed guarantees.

## Consequences and guarantees

Human approval and a technical grant are distinct. A recorded claim or unknown closure blocks unsafe replay; expiry is a pre-write control, not automatic rollback. Keep backend locking and separate operational clients from status writers/workload identity. Kubernetes RBAC CREATE is namespace-scoped, and finer restrictions need admission. The protocol cannot atomically coordinate a cloud API write, so do not infer infrastructure mutation or safety from cancellation alone.

## Validation

Reject stale grants, concurrent reservations, replacement UIDs, mismatched snapshots and uncertain closure; prove only an accepted exact claim can advance a managed attempt.

## Related decisions

- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct](0005-continuous-and-individual-requests.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)
- [ADR 0009 — Detect dependency impact without cascading infrastructure mutation](0009-dependency-impact-and-isolated-checks.md)

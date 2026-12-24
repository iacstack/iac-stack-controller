# ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/run-request-api.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/run-request-api.md); [docs/reconciliation-triggers.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/reconciliation-triggers.md)
- Related RFC/design: [docs/design/rfc-003-ondemand-overrides.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-003-ondemand-overrides.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Continuous infrastructure should be reconciled to declared intent. Event-driven Day-2 tasks such as installing an agent or starting a machine are discrete requests, not persistent desired state. Disabling a drift schedule does not mean 'run only on request', and a coalesced reconcile signal cannot preserve distinct event payloads.

## Options considered

- Reuse the stack spec for one-time parameters: creates GitOps drift and overwrites desired intent.
- Use the existing reconcile slot for every event: distinct requests can coalesce.
- Keep Continuous as the normal mode and introduce explicit opt-in OnDemand plus immutable per-request Apply (chosen).

## Decision

Continuous stacks respond to creation, changes and configured periodic drift checks; OnDemand does not start on definition changes or schedule drift. Retain `IaCStackReconcileRequest` as a coalescible check of existing intent. `IaCStackRunRequest` records an individual immutable request with frozen effective inputs and base intent identity. Allow only explicitly permitted override keys; the trusted workflow validates domain, target, and value semantics. Individual execution requires a compatible authorization handshake. Kubernetes authenticates and authorizes requests, not the event source's payload.

## Consequences and guarantees

Git remains the source of declarative definitions; events and portals do not mutate stack YAML. Separate terminal request outcomes from global convergence: a successful individual run does not promote stack-wide resolved source, drift or success timestamps. Retain receipts and explicit identities so different events are not silently merged; workflow retries must preserve the authorized snapshot.

## Validation

Verify duplicate delivery of one identity is idempotent, different target events remain distinct, forbidden overrides fail and OnDemand stays idle without an allowed request.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)

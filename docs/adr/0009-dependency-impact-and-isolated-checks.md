# ADR 0009 — Detect dependency impact without cascading infrastructure mutation

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/design/rfc-008-dependency-impact.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-008-dependency-impact.md); [docs/reconciliation-triggers.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/reconciliation-triggers.md)
- Related RFC/design: [docs/design/rfc-008-dependency-impact.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-008-dependency-impact.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Dependent stacks may become incompatible when an upstream verified apply changes its public interface. Applying every downstream stack automatically magnifies blast radius, while reading Terraform internals or sensitive outputs crosses the controller's abstraction and privacy boundaries.

## Options considered

- Trigger all downstream applies after every change: amplifies cost and can mutate unreviewed resources.
- Parse module code or copy state outputs centrally: vendor-specific and potentially exposes secrets.
- Report declared topology and offer explicitly opted-in read-only checks of public evidence (chosen).

## Decision

`kubectl iacstack impact` traverses the declared same-namespace reverse `dependsOn` graph; it identifies possible exposure, not proven real-world dependency semantics. `checkOnOutputChange: true` opts a direct edge into evidence-triggered checks. A trusted, current Continuous Verified Apply may publish only a versioned SHA-256 fingerprint of a stable public contract after verification, bound to its native UID. The first verified fingerprint establishes a baseline and identical values or uncertain results do not dispatch. Do not replicate outputs or hash sensitive low-entropy values. Use immutable `IaCStackCheckRequest` for individual Check operations, including automatic requests with source/target snapshot identity. An optional pinned checker profile has distinct identity, bounded execution and strict admission/network isolation; no fall back to Apply.

## Consequences and guarantees

Only emit a diagnostic `NoChanges` or `ChangesDetected`; do not grant a claim, mutate desired state, trigger transitive automatic checks or remediate on that basis. Check identity and absence of external write privileges must be established by platform controls, not just naming and RBAC. Bounded queues, expiry and idempotent receipts constrain dispatch. Actual remediation remains separately governed.

## Validation

Verify baseline/change/deduplication, source and target replacement, stale events, denied permissions, isolated read-only execution and non-mutation even when changes are found.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct](0005-continuous-and-individual-requests.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)
- [ADR 0011 — Keep Backstage and MCP as independent, authorized contract consumers](0011-consumer-boundaries.md)

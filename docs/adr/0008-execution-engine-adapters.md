# ADR 0008 — Support Tekton as an opt-in alternative through adapters

> v0.7 design. [ADR 0020](0020-authorized-execution-profiles.md) supersedes only the requirement for every integration to use a static alias. [ADR 0021](0021-tekton-contract-roles.md) adds opt-in evidence roles.

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration; CustomRun design decision recorded in RFC-007 on 2026-12-23)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/design/rfc-007-tekton-engine.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-007-tekton-engine.md); [docs/design/rfc-005-007-development.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-007-development.md); [internal/execution/engine.go](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/internal/execution/engine.go)
- Related RFC/design: [docs/design/rfc-007-tekton-engine.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-007-tekton-engine.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Platform teams may already operate Tekton instead of Argo Workflows. A second engine should not duplicate reconciliation logic, require an extra executor or change infrastructure semantics. Approval waiting by holding a runner pod is expensive at fleet scale.

## Options considered

- Require Argo everywhere: simplest integration but excludes existing Tekton environments.
- Create a workflow DSL or emulate the entire Argo API on Tekton: large maintenance burden and hides native engine contracts.
- Preserve the mode-independent execution contract and implement narrowly scoped native adapters (chosen).

## Decision

Keep Argo as default; register Tekton as an explicit experimental opt-in alternative, including Tekton-only or mixed installations. Keep engine binding in the authorized alias; `execution.Engine` separates Snapshot, Validate, Create, Get and Cancel, with a separate approval interface. Admit a pinned Pipeline spec and submit a bounded inline snapshot; read trusted TaskRun results and child identities from actual native UIDs. Use Tekton `CustomRun` (IaCStackApprovalGate) with its reconciler in the manager to represent waiting approval without requiring a polling runner pod. Reuse IaCStackApproval and technical claims rather than a second approval service. Use a protected, immutable review artifact with bound digest and plan identity; do not put state, binary plans or credentials into it.

## Consequences and guarantees

No controller-managed engine installation, DSL or mandatory Tekton Dashboard, Results service, Triggers or Chains. A PVC-backed Terraform integration may still retain a storage-related affinity assistant; zero waiting runner pods does not imply every workload consumes zero resources. Native engine details remain adapter-local, and capabilities are explicit. The acceptance target is equivalent contract semantics, not identical native resources or an assertion that either engine is universally superior.

## Validation

Compare both engines against the same lifecycle/authorization contract, including CustomRun wait, cancellation, claims, failure, retry, UID replacement, and bound results. See RFC-007.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0007 — Delegate only evidence-bound manual retry](0007-manual-retry-and-closure.md)
- [ADR 0009 — Detect dependency impact without cascading infrastructure mutation](0009-dependency-impact-and-isolated-checks.md)

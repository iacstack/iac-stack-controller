# ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/architecture.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/architecture.md); [docs/implementation-architecture.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/implementation-architecture.md)
- Related RFC/design: See official references.
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Existing infrastructure teams have modules, playbooks, scripts, remote state, deployment workflows and ownership boundaries. Replacing them makes adoption expensive and risks losing the state identity of already-managed resources. They need consistent lifecycle coordination and visibility without committing to another infrastructure language.

## Options considered

- Embed Terraform and other tool implementations in the controller: straightforward for one tool, couples core semantics and upgrades to its internals.
- Introduce a proprietary infrastructure abstraction or state manager: richer central control, high migration cost and duplicated ownership.
- Reconcile intent in Kubernetes while delegating execution to trusted workflows (chosen): common contract with freedom of implementation.

## Decision

`IaCStack` is the declarative intent in the Kubernetes API. The controller manages reconciliation, dependencies, scheduling, exclusivity, deletion policy, lifecycle and technical authorization; it does not execute infrastructure changes. The adapter translates the execution contract, the external engine orchestrates the steps, the workflow owns source/target validation, identity, state configuration, policy, execution and verification, and the IaC tool performs the operations. Reuse existing modules and state with verified source and backend binding; ensure the previous automation has relinquished conflicting write authority. GitOps is optional and vendor-neutral; any authorized Kubernetes API client can declare intent.

## Consequences and guarantees

Treat Kubernetes CRDs, status, events and RBAC as the public coordination surface. Do not add a new IaC language, workflow DSL, IDP, policy evaluation engine or state store to the core. Namespace separation is not state isolation; external locking and ownership remain essential. Support for a tool requires a conforming integration, not merely its executable.

## Validation

Demonstrate an existing resource adopted without changing its identity or backend ownership; verify lifecycle coordination independently of the workflow's internal steps.

## Related decisions

- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)

# ADR 0002 — Use a versioned execution contract and platform-registered integrations

> v0.7 design. [ADR 0020](0020-authorized-execution-profiles.md) supersedes only the requirement for every integration to use a static alias. Platform authorization remains mandatory.

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/iacstack-execution-contract.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/iacstack-execution-contract.md); [docs/implementation-architecture.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/implementation-architecture.md)
- Related RFC/design: [docs/design/rfc-001-iac-policy-gate-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-001-iac-policy-gate-integration.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

The reconciliation loop must understand what an execution means without parsing Terraform logs, Ansible tasks or engine-specific steps. Untrusted stack authors must not select arbitrary workflows or execution identities.

## Options considered

- Interpret engine-native phase and tool-specific logs as outcomes: easy to start, cannot reliably distinguish verified infrastructure success.
- Mandate a fixed pipeline layout: restrictive and duplicates existing automation.
- Use a typed, bound contract exchanged by adapters, with registered integrations (chosen).

## Decision

Register integration aliases, authorized template, ServiceAccount and contract transport with the platform; use a default alias if none is declared. Exchange intent (canonical hash, stack UID, generation, revision, source, inputs and operation), observed immutable source and opaque target binding, progress, authorization and verified result. The executor remains responsible for validating the binding. The contract uses `intent` and `approvalRequest`; preferred output aliases are `executionBinding`, `executionProgress`, `authorizationRequest`, `executionResult`, while configured legacy transports remain supported. Pins and bindings persist for retries, periodic checks and destruction rather than resolving a moving reference blindly.

## Consequences and guarantees

Outputs describe structured state, not an arbitrary new workflow language. Native executor success alone is insufficient; a result must correspond to the elected attempt and contract. Missing, stale or malformed evidence cannot prove success or no drift. Expose new contract capabilities additively and treat absence as unknown, not permission or support. Changes in defaults or registries cannot silently rebind an existing attempt.

## Validation

Exercise custom conforming workflows, alias mapping and replacement of native objects with matching names but different identities; reject stale or mismatched evidence.

## Related decisions

- [ADR 0001 — Kubernetes-native lifecycle coordination, not an infrastructure executor](0001-kubernetes-native-lifecycle.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)
- [ADR 0009 — Detect dependency impact without cascading infrastructure mutation](0009-dependency-impact-and-isolated-checks.md)

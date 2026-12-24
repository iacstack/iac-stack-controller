# ADR 0004 — Keep deterministic policy, human approval and controller authorization separate

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: main baseline `1cb0b8cf6fba`; [docs/iacstack-execution-contract.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/iacstack-execution-contract.md); [docs/managed-approval.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/managed-approval.md)
- Related RFC/design: [docs/design/rfc-001-iac-policy-gate-integration.md](https://github.com/iacstack/iac-stack-controller/blob/1cb0b8cf6fba47fd7e514285cee0a7ad6bbb723d/docs/design/rfc-001-iac-policy-gate-integration.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Policy evaluation and operational approvals are independent concerns from deciding whether an attempt remains current. A policy decision can become stale, and tool-specific policy logic in the controller would prevent integrations with different governance models.

## Options considered

- Implement OPA or a dedicated policy engine inside the controller: consumes every policy/tool concern and ties core availability to evaluation.
- Use an unconditional workflow resume or approval as authorization: cannot bind a review to the precise plan and attempt.
- Keep policy and human review in the trusted workflow, with technical authorization in the controller (chosen).

## Decision

Use policy evaluation within the execution workflow; IaC Policy Gate is an independent deterministic evaluator and reference integration, not a controller requirement. Distinguish Allow/AutoApply, RequireApproval, Deny and technical evaluation errors. Bind decision and review evidence to the correct attempt, immutable plan identity and relevant policy revision. Managed approval records express an explicit human Approve or Reject, separate from controller authorization. When the profile enables authorization, the controller revalidates current eligibility and the runner requests the final technical claim before mutation.

## Consequences and guarantees

Do not convert `Deny` into a technical retry or an automatic override. No LLM decides policy. Users need only appropriate review rights and evidence access, not runner or status-write privileges. The workflow's governance decisions do not substitute for backend identity and locking; controller claims do not substitute for the applicable policy/human gate.

## Validation

Verify allow, deny, required approval, stale approvals, technical errors and review integrity with a bound result and separately enforced authorization.

## Related decisions

- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)

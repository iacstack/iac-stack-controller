# ADR 0007 — Delegate only evidence-bound manual retry

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/design/rfc-005-change-windows.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-change-windows.md); [docs/reconciliation-triggers.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/reconciliation-triggers.md)
- Related RFC/design: [docs/design/rfc-005-change-windows.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-change-windows.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

An operator needs to recover from transient execution failures without altering a Git-managed stack, bypassing approval or repeating a possibly applied mutation. Native object absence and failed observations are not evidence of safe closure.

## Options considered

- Retry on any failure or reset automatic budget: risks repeating writes and bypassing governance.
- Require an administrator to edit an annotation or stack spec: burdens operators and can conflict with GitOps.
- A separately authorized, immutable retry request for a specific failed attempt (chosen).

## Decision

Provide `kubectl iacstack retry` and `IaCStackRetryRequest` with deterministic identity bound to the exact stack UID, revision, attempt sequence, previous native UID, intent and integration snapshot. Only a confirmed terminal pre-claim technical failure with reproducible binding is eligible. Revalidate before reservation using the shared CAS scheduler and preserve original trigger, inputs and integration. Start a fresh attempt with a new plan and required governance; do not reset automatic retry budget or reopen the original terminal run receipt. `retryEligible` and `retryBlockedReason` expose the controller's observation, not caller authorization. Distinguish `Active`, `Confirmed`, `Unknown` and `NotStarted`; `observationEndedAt` is not executor `finishedAt`.

## Consequences and guarantees

Policy refusal, successful outcomes, a recorded claim or uncertain execution closure are not safe manual retries. An ambiguous submission is inspected by the same request identity instead of resending blindly. Clients require target-specific Kubernetes rights; broad stack mutation is unnecessary. Calendar constraints remain tied to the original trigger.

## Validation

Verify reproducible retry, stale snapshots, missing/uncertain execution, claim already recorded, denied policy and duplicate submission without changing the original receipt.

## Related decisions

- [ADR 0002 — Use a versioned execution contract and platform-registered integrations](0002-contract-and-registered-integrations.md)
- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct](0005-continuous-and-individual-requests.md)
- [ADR 0006 — Constrain periodic drift remediation without blocking normal delivery](0006-drift-remediation-windows.md)
- [ADR 0010 — Expose optional, truthful fleet observability without a monitoring dependency](0010-observability.md)

# ADR 0006 — Constrain periodic drift remediation without blocking normal delivery

- Status: Accepted (retrospective architecture/design record)
- Date (UTC): 2026-12-24 (registration)
- Product / context: IaC Stack Controller
- Base and official references: development design snapshot `ec20cee51f28`; [docs/design/rfc-005-change-windows.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-change-windows.md); [docs/design/rfc-005-007-development.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-007-development.md)
- Related RFC/design: [docs/design/rfc-005-change-windows.md](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/docs/design/rfc-005-change-windows.md)
- Decision authority: project maintainer; recorded public design and contract sources above.

## Context and problem

Organizations need drift detection around the clock yet often restrict when automated remediation can touch production. A universal change window would block initial delivery, explicit reviewed operations and unrelated Day-2 work. Closing a window mid-apply can leave infrastructure in an uncertain state.

## Options considered

- Pause all reconciliation or all apply activity: excessive coupling to unrelated delivery paths.
- Enforce a Cron check only at scheduling: permits a long plan or approval to trigger an out-of-window write.
- Scope calendars to periodic Apply remediation and enforce the boundary before the claim (chosen).

## Decision

`driftRemediationWindows` is platform installation configuration, using five-field Cron openings in named IANA time zones with elapsed duration. Within a scope allow rules form a union; global and applicable namespace allow sets intersect, and active deny rules veto. Preserve original trigger provenance; only periodic Apply remediation and its continuations obey the calendar. Require a compatible managed authorization handshake. When closed, revoke an unclaimed grant, end the attempt without applying and preserve detected drift and `WaitingForDriftRemediationWindow`. Replan on the earlier of an opening and the next check. `nextAllowedWindow` communicates a proven UTC opening when known, not a reservation.

## Consequences and guarantees

Normal creation, changed intent, explicit reconcile, individual operations and destroy are not implicitly subject to this drift-only feature. A claimed apply may complete after closing; do not kill it, reuse old plans or carry forward approvals. Coordinated configuration rollouts, consistent clocks and explicit handling of DST and overlapping intervals matter. Invalid calendars fail closed; do not enable calendars on incompatible legacy aliases.

## Validation

Check DST skips/repeats, overlapping allow/deny rules, fresh planning after defer, preserved drift and the race between closing and accepting a claim.

## Related decisions

- [ADR 0003 — Bind authorization to an exact attempt and serialize writes](0003-execution-identity-and-claim.md)
- [ADR 0004 — Keep deterministic policy, human approval and controller authorization separate](0004-policy-and-human-approval.md)
- [ADR 0005 — Keep Continuous reconciliation and OnDemand operations distinct](0005-continuous-and-individual-requests.md)
- [ADR 0007 — Delegate only evidence-bound manual retry](0007-manual-retry-and-closure.md)
- [ADR 0008 — Support Tekton as an opt-in alternative through adapters](0008-execution-engine-adapters.md)

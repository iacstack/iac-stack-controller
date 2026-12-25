# ADR 0016 — Evaluate separation of declarative intent, operational configuration and execution identity

- Status: Proposed; requires code investigation, design review and qualification.
- Context: v0.6.0 Continuous, DriftCheck and individual request behavior.

## Problem

In a field observation, adding and removing a drift interval changed the intent hash and started GitOps runs, including cancellation of a waiting attempt. A failed individual request and a successful no-change request were each followed by an additional GitOps run without a declarative spec edit. Do not assume the hash alone is the root cause until code and state transitions are reviewed.

## Options

- Retain the current implementation and document limits: compatible, but leaves unnecessary execution cost and interruptions.
- Special-case each trigger in isolation: potentially small, but risks bypassing recovery or allowing inconsistent binding.
- Separate the concepts of base declarative convergence, effective execution intent, operational scheduling policy and execution identity: preferred for investigation, subject to compatibility analysis.

## Proposed behavior

Schedule or retry-policy edits should not by themselves imply new infrastructure intent. Preserve active valid approvals when only scheduling changes. A real source/input/target/contract/security change can invalidate the earlier intent. Evaluate each field before excluding it from any hash. Keep last reconciled base evidence separate from the latest individual execution result. Do not change plan, claim or gate identity just to avoid a redundant workflow.

| Outcome | Desired behavior |
| --- | --- |
| NoChanges for unchanged previously converged base | Close individual request without an unnecessary GitOps run. |
| Failure proven before any Apply | Preserve base evidence and decide whether a new run is actually needed. |
| Failure or uncertain closure during Apply | Do not suppress necessary recovery or assume state unchanged. |
| Successful effective overrides that differ from base | Define convergence/restoration behavior; reconcile when necessary. |
| Real declarative change during individual execution | Process the new intent under exclusivity and existing authorization. |
| Timer edit while gate waits | Preserve the valid attempt when only scheduling changes. |

Define timer disable, retry already in progress, restart recovery, migration of stored hashes and default/alias changes. Keep the identity binding to stack UID, actual native workflow UID, sequence, attempt and request UID. Sequence is not the retry count. Retain historical workflow references subject to RBAC and retention; no new history API is promised here.

## Validation and compatibility

Exercise schedule-only edits, detection without mutation, manual approval and rejection, Direct/OPA, compatible read-only check, request no-change, blocked or partial Apply, override restoration, real spec change, concurrent triggers and restart, old/new hash migration without mass re-execution. Preserve the accepted guarantees in [ADR 0003](0003-execution-identity-and-claim.md), [ADR 0005](0005-continuous-and-individual-requests.md), [ADR 0006](0006-drift-remediation-windows.md) and [ADR 0007](0007-manual-retry-and-closure.md). Any superseding decision requires maintainer review; this proposal is not released behavior.

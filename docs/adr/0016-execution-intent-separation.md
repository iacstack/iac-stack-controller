# ADR 0016 — Evaluate separation of declarative intent, operational configuration and execution identity

> v0.7 design. [ADR 0019](0019-lifecycle-invariants.md) and [RFC 009](../design/rfc-009-execution-identity-and-native-inputs.md) specify the decision boundaries for this design.

- Status: Accepted for v0.7.0 development. Qualification pending.
- Context: v0.6.0 Continuous, DriftCheck and individual request behavior.

## Problem

In a field observation, adding and removing a drift interval changed the intent hash and started GitOps runs, including cancellation of a waiting attempt. A failed individual request and a successful no-change request were each followed by an additional GitOps run without a declarative spec edit. The v0.6 controller compared the entire intent including Kubernetes generation. It also forced a new base execution after every terminal Continuous individual request, independently of the effect or previous evidence.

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

## Candidate implementation

* Keep the wire intent, hash, identity, request generation and decision unchanged on a reserved attempt. A separate definition digest covers the complete spec except interval, Cron, drift check mode and retry policy. Normalize an omitted Continuous default. Compare UID, revision annotation, deletion, operation, source, inputs and workflow against the frozen intent as well. Never use a digest as a grant.
* For an older attempt with the same generation and matching base, checkpoint the digest with a status resource-version precondition, without creating a workflow. If generation already differs and there is no checkpoint, equivalence is unknown. Retain conservative reconciliation. Upgrade the controller, runners and CLI together. A v0.6 consumer can still reject a grant after a timer edit.
* New requests and delegated retries still require current generation. Re-evaluate configured delays before reserving a retry. An accepted retry retains its frozen request. Changing retry policy does not reopen a closed receipt. Keep the last base observation as the drift clock across individual runs. An already due interval can fire a DriftCheck immediately. Disabling scheduling prevents future ticks and leaves the active workflow subject to existing governance.
* A successful base with confirmed closure on the same registration can be carried across a Continuous request as a small proof of the base hash, sequence and reason. Preserve this proof after NoChanges, a confirmed failure before claim, or Verified with the same inputs. A failure remains visible. A changed override applied successfully requires fresh base reconciliation. Missing proof never turns a partial operation into global verification. A missing or uncertain outcome blocks automatic replay. Receipts remain independent of the coalescing slot.
* An active integration snapshot mismatch blocks pending restoration. A changed effective registration after success requires a new convergence pass. A stack UID change, a revision edit, suspension, target changes and lifecycle controls retain their original guards. A scheduler edit cannot grant a claim or change a reviewed plan.

## Validation and compatibility

Exercise schedule-only edits, detection without mutation, manual approval and rejection, Direct/OPA, compatible read-only check, request no-change, blocked or partial Apply, override restoration, real spec change, concurrent triggers and restart, old/new hash migration without mass re-execution. Preserve the accepted guarantees in [ADR 0003](0003-execution-identity-and-claim.md), [ADR 0005](0005-continuous-and-individual-requests.md), [ADR 0006](0006-drift-remediation-windows.md) and [ADR 0007](0007-manual-retry-and-closure.md). Any superseding decision requires maintainer review; the candidate remains unpublished.

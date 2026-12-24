# Drift remediation and Tekton development contract

Branch implementation only. The released v0.5.0 contracts, release artifacts and default Argo integration remain the compatibility baseline. See the decisions in [RFC-005](rfc-005-change-windows.md) and [RFC-007](rfc-007-tekton-engine.md), the [execution contract](../iacstack-execution-contract.md) and the [examples](../../examples/tekton/README.md). No new engine is qualified for production.

## Installation and trust boundaries

Apply the seven CRDs from this branch in place before running the manager. Helm does not upgrade existing CRDs on upgrade. Reconcile the new RBAC along with the manager and CLI. Stack controllers now observe claim, retry and check requests even in Argo-only mode. Engine informers and executor RBAC are conditional on the platform alias registry. An empty engine selects the existing Argo adapter. Its snapshot keys remain unchanged unless the managed claim or review digest is explicitly enabled. Tekton persists engine, API version, kind, namespace, account, Pipeline name and digest. Existing workflow name and UID keys identify the native object for either engine.

Use trusted namespaces. Keep executor write permissions, status updates, workload creation, impersonation and service account use away from operational clients. Only the controller updates Stack and RetryRequest status. Only the adapter identity updates CustomRun status. Native Kubernetes RBAC cannot restrict CREATE by the referenced stack, or status updates by ownership. Delegate at a namespace boundary, or enforce per-stack and per-service-account restrictions with admission. Separate decision rights from retry rights. Audit the authenticated API identity. A caller-provided actor, annotation or label is never proof of authorization.

The runner for the new handshake needs GET on stacks and CREATE on claims in the target namespace. Remove legacy stack status patch permissions from this account. Trusted legacy Argo integrations retain their documented claim admission controls. Never mix a legacy patch-capable identity with a managed runner. Admission must also prevent users from launching arbitrary pods with a runner identity. The reference runner publishes review Secrets into a dedicated execution namespace. Prevent arbitrary service-account-token Secret creation by admission. Restrict the publisher to immutable opaque review objects and disallow replacement. Reviewers need GET on the relevant review only. Keep state and credentials outside that authorization boundary.

Use the same immutable config on all replicas. Drain old attempts before switching a claim protocol, enabling windows or changing an alias. Avoid overlapping leaders with different calendars. Invalid calendars reject configuration at startup. Restoring the previous config is an operator action. A previously launched workflow with no handshake cannot be retroactively made safe.

## Time and evidence

The five-field cron selects openings in the named IANA zone. Duration is elapsed time in [1 minute, 7 days]. At most 32 named rules are accepted. Global and matching namespace allow sets each require at least one open rule when present. Any active deny vetoes them. Intervals include their start and exclude their end. Evaluation uses absolute UTC instants, including both occurrences of a repeated wall minute and no invented occurrence of a skipped minute.

Only periodic Apply reservations are subject to this check. New retries and dependency continuations retain the original trigger. A pre-upgrade retry without provenance is treated conservatively when a calendar applies. Creation, a changed definition, explicit reconcile, individual requests and Destroy are independent. Never enable a calendar on an incompatible alias and expect a read-only variant. Periodic scheduling reports `WindowHandshakeRequired` until the platform registers a compatible workflow.

A closed window revokes an unclaimed grant, cancels the native attempt and preserves drift. The scheduler waits for the earlier of the next periodic check and a provable opening. It makes a fresh plan and decision. No state lock, plan, approval or grant is carried forward. A normal deferral consumes no failure budget. Repeated checks while closed are intentional. The next opening is a projection, never a reservation. The search walks at most 64 rule boundaries and wakes at a conservative edge if inconclusive. It does not guess dates.

The grant is scoped to the current request, execution UID, plan token, policy revision and expiry. It lasts at most one minute, clipped by policy and approval deadlines. The runner CLI submits a single immutable `IaCStackClaim` named `claim-<workflow>`. The controller rechecks live evidence and commits the API-assigned claim UID through the same Stack resourceVersion as cancellation. A stale grant, an ambiguous CREATE or a pre-existing claim cannot be adopted. Only the creating process that observes its accepted UID, token, grant and live definition may proceed. The controller reserves two seconds at the edge and the runner checks again with a one-second margin. Run the command immediately before the first write. Keep clocks synchronized. These margins do not provide atomicity with a cloud provider or protect against arbitrary process suspension after the last check. Preserve backend locking and investigate post-claim interruption. Closing a window never terminates an accepted apply.

## Public observations and retry

Read `status.execution` on the Stack or `execution` in `kubectl iacstack status STACK -n NS -o json`. These fields are additive and optional.

| Field | Meaning |
| --- | --- |
| `closure` | Active, Confirmed or Unknown. Request rejection before reservation uses NotStarted. |
| `nextAllowedWindow` | UTC RFC3339 opening while periodic remediation is deferred. Absent when unknown or irrelevant. |
| `retryEligible` | Observed eligibility for a delegated retry. Absence means unknown, including older controllers. False is distinct from absent. |
| `retryBlockedReason` | Controller diagnostic when blocked or evidence is unavailable. Absent when eligible. |

`ExecutionActive` means follow the current attempt. `NotTechnicalFailure` excludes success, policy refusal and normal waiting. `Suspended` and dependency reasons require restoring readiness. `StaleAttempt` and `IntegrationChanged` require checking the registered definition. `UnresolvedTarget` means no reproducible source or destination was available. `ExecutionUnconfirmed`, `ExecutionMissing`, `ClaimRecorded` and `OutcomeUncertain` require inspecting the original execution and external state. `EvidenceUnavailable` is inconclusive. `RetryRequestExists` directs clients to inspect the existing record. An observed true value grants no permissions. Kubernetes authenticates and authorizes creation, and the controller repeats the checks when reserving.

```sh
kubectl iacstack status receipt -n production -o json
kubectl iacstack retry receipt -n production --execution-uid "$FAILED_UID" -o json
kubectl get iacstackretryrequests -n production
```

Only GET on stacks and CREATE/GET on `iacstackretryrequests` are needed for submission and readback. The namespace-scoped immutable spec contains the stack UID, generation, exact revision, sequence, attempt, previous workflow and UID, intent hash, origin, RunRequest UID and snapshot hash. `retry-<workflow>` is deterministic. Repeated transport uses this same identity and checks the stored spec. For automation pin the previous UID and inspect the same request after an ambiguous result. A submission receipt is distinct from acceptance and infrastructure success.

Only a confirmed terminal pre-claim technical failure with a reproducible binding can be retried. A failed lookup never licenses replay. The shared scheduler reserves a new sequence, increments the attempt without resetting automatic budget, and reuses frozen effective inputs and registration. The first successful Stack CAS wins competition with automatic retry and other requests. Original terminal RunRequests remain unchanged. The retry record is a separate projection of the reserved attempt. Individual request deletion or replacement invalidates its binding. The administrative retry annotation remains restricted to administrators and is not the delegated API. An unreserved retry expires after 24 hours. Retain decisions, review evidence and request records through closure and audit. Enforce quotas and platform retention, as there is no new garbage collector.

## Evidence limits

The small local smoke used Kubernetes v1.35.0, Tekton Pipelines v1.18.0 and Argo Workflows v4.1.7. Tekton-only and mixed installations were exercised. The Day-2 example went through an immutable RunRequest, plan, CustomRun, approval, injected denial of claim creation, delegated retry, new approval and Verified. Original requests stayed Failed. The final Day-2 profile had no running pod in the executor namespace while waiting. The PVC-backed prototype retained a Tekton affinity assistant. The Argo probe completed its initial managed claim and verification with the calendar closed. A later periodic attempt reported drift, terminated without a second claim and retained the waiting reason and UTC opening. The Terraform Pipeline passed server dry-run only in that initial smoke. Subsequent hardening and schema edits received focused local checks, not another full cluster run.

Still pending are the RFC acceptance matrices, real Terraform/OpenTofu and storage qualification, HA/clock-skew races, extended retention and upgrade/rollback, large concurrent waits, observability dashboards and external clients. No AWS/EKS, publication, release qualification or production claims.

## Follow-up development evidence

Subsequent isolated Kind runs exercised the real Terraform and OpenTofu PVC examples through plan, sanitized preview, CustomRun approval, claim, apply and verification against a Kubernetes backend. The CLI read the same preview bytes through plan and artifact paths. Negative cases included replacement of the review Secret, policy denial, human refusal, timeout and cancellation. An HA test replaced the elected controller during a pending review. Revoking the claim grant from the runner produced a pre-claim failure. A fresh manual retry received a new plan and UID and left the initial request Failed. The offline Argo check compared public contract versions on a direct edge. These cases exercise the selected workloads and test profiles, not a claim of production readiness. The [Kind scenarios](../../tests/e2e/rfc_kind.py) record identifiers and assertions.

## Integration handoff

The [impact and check RFC](rfc-008-dependency-impact.md), [snapshot gauges](../observability-contract.md), [preview](../managed-approval.md) and [alias capabilities](../iacstack-execution-contract.md) extend this development branch. Use the branch CRDs, RBAC, CLI and manager together. The v0.5.0 baseline keeps Argo, the reconcile slot and the individual Apply API. Consumers must tolerate absent extensions and unknown enum values. Validate the release combination separately.

* For RFC-004, verify that the authenticated user can access each target, including effective Kubernetes rights. Read-only topology requires a namespace list. Pin native UID and evidence before revealing logs or approval content. Require a fresh plan after retry.
* For RFC-006, verify separate tool permissions for diagnostics, confirmation and named request creation. No implicit approval or automatic retry. Confirm the target and failed UID before CREATE. Use server eligibility, inspect ambiguous delivery by deterministic name, and return the actual UID.
* For both, isolate same-name stacks across clusters and namespaces, report stale, forbidden, expired and missing data separately, and preserve a failed original receipt after successful retry. Treat Check as unsupported until explicitly integrated. Verify cache outage and HA deduplication. No consumer repository is changed by this work.
* Retest target-specific admission, upgrade from deployed v0.5.0 CRDs, rollback with drained attempts, retained artifacts, TLS and live user credentials with the joint candidates. Passing Kind cases alone does not qualify these integrations.

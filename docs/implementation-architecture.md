# Implementation architecture

[Architecture](architecture.md) defines ownership. This page follows a reconciliation in the v0.7 candidate from an API event to an observed outcome. Argo remains the default. Tekton requires explicit configuration and is experimental.

## Control loop

| Step | Implementation | Invariant |
| --- | --- | --- |
| Observe | [Watches](../internal/controller/watch.go), [reconciler](../internal/controller/reconciler.go) | Inspect current API state after a watch or requeue. A notification can be repeated or superseded. |
| Resolve | [Stack model](../internal/controller/model.go), [execution interface](../internal/execution/engine.go) | Capture stack UID, generation, revision, operation, JSON inputs and selected execution profile. Validate the registration and keep the selected reference and binding with the attempt. |
| Schedule | [Schedules](../internal/controller/drift_schedule.go), [windows](../internal/controller/windows.go), [retry](../internal/controller/retry.go) | Evaluate dependencies and suspension. Preserve trigger and retry origin. A periodic repair needs a valid window at authorization and claim. |
| Reserve | [Attempts](../internal/controller/attempts.go), [requests](../internal/controller/run_request.go), [checks](../internal/controller/check.go) | Use API concurrency checks. Coordinate per stack across leaders and retries. A receipt belongs to one request. Request acceptance alone does not mean execution succeeded. |
| Authorize | [Approval](../internal/controller/approval.go), [grant](../internal/controller/grant.go) | Keep human decisions separate from a technical grant and its effective claim. A stale grant cannot authorize a different attempt. |
| Observe outcome | [Contract](../internal/execution/contract.go), [closure](../internal/controller/closure.go) | Validate identity and reported evidence. Distinguish terminal observation from a loss of evidence. The controller does not read provider state to invent success. |

The registration defines what the integration can do. The stack owner sets `spec.workflowRef.name` to a native definition in the configured scope or a static alias. See [native resolution](../internal/controller/native.go) and [the trust boundary](adr/0017-native-workflow-references.md). Keep controller configuration, native status, approval decisions and claim permissions separate. Never give an operational client controller credentials. Validate repository, module, target and backend inside the trusted integration.

## Reconcile from durable evidence

The control loop separates [definition, base proof, effective intent and attempt](design/rfc-009-execution-identity-and-native-inputs.md). Read only the fields needed for the next decision. Missing, malformed, `false` and `0` have different meanings. Keep unrelated status fields intact, use the observed resource version and reobserve after conflicts. An uncertain operation cannot be replayed to make a receipt look complete.

An operational edit may leave the attempt hash and generation unchanged. Evaluate generation compatibility with [the shared rule](../internal/execution/definition.go). The fleet projection still requires a current status and Condition. After a valid timer edit, a pending gate can regain its original wait timestamp once observed. See [lifecycle invariants](adr/0019-lifecycle-invariants.md).

## Adapter paths

| Stage | Argo Workflows | Tekton Pipelines |
| --- | --- | --- |
| Resolve and dispatch | [Argo adapter](../internal/execution/argo/adapter.go) submits a Workflow using a registered WorkflowTemplate. | [Tekton adapter](../internal/execution/tekton/adapter.go) checks a registered Pipeline specification and creates a PipelineRun. |
| Observe before mutation | Decode contract outputs and the managed suspend node when present. | [Observe](../internal/execution/tekton/observe.go) verifies the run and child references. Plan evidence comes from a TaskRun while the PipelineRun is active. |
| Wait for human review | The managed path uses the corresponding Argo node. | The [gate reconciler](../internal/execution/tekton/gate.go) handles a bound `tekton.dev/v1beta1` CustomRun. No approval Pod or second decision store is required. A workspace affinity assistant can be present. |
| Apply and verify | The workflow enforces policy, checks the saved plan, claims where required, mutates and verifies. | A separate TaskRun follows the same contract. Do not add native retries for mutable work or move side effects into finally tasks. |

The adapter is part of the controller. Engine installation, workload identities, storage and pipeline authorship remain platform responsibilities. Install the matching CRDs and permissions for each enabled engine. Argo-only and Tekton-only installations can run independently. In a mixed profile test the identity and RBAC of each alias independently.

The [Tekton roles design](design/rfc-010-tekton-task-roles.md) maps producers from the verified inline definition. The adapter and readers compare the actual children against that map and previously observed UIDs. A skipped approval task cannot authorize a required review. For a marked write wait for the bound running apply child before granting. Auxiliary tasks do not produce contractual results. Check native completion and functional evidence even when the effect precedes a final notification.

## Request paths and evidence

- [Reconcile requests](reconciliation-triggers.md) coalesce repeated requests in a per-stack slot. [OnDemand](run-request-api.md) uses a separate immutable request with pinned target and validated overrides.
- An [eligible retry](design/rfc-005-change-windows.md) creates a new request bound to the failed execution. Revalidate current identity and eligibility on reservation. An old request remains terminal. Re-evaluate governance on the new attempt.
- [Output evidence](../internal/controller/output_event.go) records a trusted digest on a current, verified continuous Apply. Establish a comparable baseline before emitting changes. A changed digest can enqueue a direct subscriber with `checkOnOutputChange`. A [read-only check](../internal/execution/readonly/native.go) uses an isolated integration. Distinct pending checks have a per-UID limit of 16 and a 24-hour reservation deadline. See [dependency impact](design/rfc-008-dependency-impact.md).
- When `reviewDigest` is enabled, verify the SHA-256 of the exact sanitized bytes presented, the execution UID and the plan identity before approving. Verify the private saved plan separately at apply. A legacy preview without a digest lacks this evidence.
- A valid claim permits the authorized operation to start. Closing a calendar afterward must not terminate it. A post-claim interruption can leave partial writes or a backend lock. Inspect the owner, live target and state before recovery. Never infer eligibility from a finished Pod.

## Adoption and operations

For an existing stack, preserve the backend key, state lineage and target identity. Validate the handover with a read-only plan and stop the previous writer before enabling a mutating path. A rollback of controller binaries does not restore state or undo changes. Keep CRDs and quiesce incompatible operations before considering rollback.

Read `status.execution.closure` alongside the reason, UID and generation. `Active`, `Confirmed` and `Unknown` describe the available closure evidence. A confirmed blocked execution can have a finish time. A missing execution or uncertain outcome cannot supply one by inference. Use [observability](observability-contract.md) to separate cache availability, configured monitoring and pending drift. History is limited by native object, private artifact, log and decision retention.

[Execution contract](iacstack-execution-contract.md) · [CLI](iacstack-execution-cli.md) · [Operations](operations.md) · [Legacy Argo flow](iacstack-execution-responsibilities.svg)

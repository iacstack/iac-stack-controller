# Reconciliation triggers

The controller admits triggers through an authorized execution profile. Argo is the default and Tekton requires explicit configuration. Triggers never grant workflow authorization or human approval.

`Continuous` is the default when `spec.reconciliation.mode` is absent. It retains create/spec-change reconciliation and optional periodic checks. `OnDemand` waits for an explicit request: create, definition edits and elapsed time do not start a workflow. It reports Idle while eligible and waiting, rejects drift interval/cron and destroy settings, and retains infrastructure on definition deletion. Suspension, dependencies, exclusivity and retry checks remain in force.

[Configure cron, remediation windows and individual requests](https://iacstack.io/docs/tutorials/reconciliation-triggers/). A stack schedule controls detection. Controller Helm values limit periodic repair starts.

## Individual operations

Use one immutable `IaCStackRunRequest` per operation when inputs or independent event identities matter. It works in either mode with a registered authorization-enabled integration. `kubectl iacstack run STACK --name REQUEST -n NAMESPACE --input KEY=VALUE` captures the current stack UID/generation/revision before strict creation. Version 0.8.5 adds `--input-json KEY=JSON` for [typed temporary inputs](run-request-api.md#typed-replacements). Each request has its own status; three different requests do not share the slot below. Allowed overrides are a bounded map of declared input constraints, not arbitrary stack patches.

See the [request API/queue/retention contract](run-request-api.md), [local Day-2 example](../examples/day2-ondemand/README.md) and [status commands](#inspect-one-request). Submission is not acceptance or authorization. Creation initially belongs to maintainers; request-only RBAC is not target authorization.

## Timer edits in v0.8.5

Updating only the interval, calendar or retry policy does not itself launch GitOps or replace an active managed approval. The execution hash belongs to its frozen attempt. A subsequent reservation uses the current generation. Disable a schedule to stop future checks. Review an existing request separately. A due schedule can fire immediately after editing. See [migration and safety boundaries](adr/0016-execution-intent-separation.md).

A periodic `DriftCheck` uses the registered workflow and can reach apply after governance and claim. The separate `capabilities.check` flag concerns read-only check requests. The execution sequence increments on each reservation. Attempt starts at zero and increments for automatic retries, bounded by maxRetries. Legacy annotation retries and new business operations can reset attempt.

## Trigger and permission boundaries in v0.8.5

```mermaid
flowchart TD
  Spec[Declarative change] --> Base[Continuous base work]
  Event[Individual request] --> Admit[Check UID, generation and revision]
  Timer[Interval or Cron due] --> Mode{Drift mode}
  Mode -->|ReadOnly| Check[Isolated CheckRequest]
  Mode -->|Reconcile| Periodic[Periodic attempt]
  Retry[Eligible retry] --> Origin{Original cause}
  Origin -->|Periodic| Periodic
  Origin -->|Explicit| Admit
  Base --> Guard[Dependencies and exclusive reservation]
  Admit --> Guard
  Periodic --> Guard
  Guard --> Plan[Plan and governance]
  Plan -->|Eligible mutation| Start{Periodic repair}
  Start -->|Yes| Window[Recheck window at grant and claim]
  Window --> Claim[Claim before mutation]
  Start -->|No| Claim
```

Changing only the scheduling controls differs from a due event. Removing an interval blocks future ticks. Switching to ReadOnly invalidates an unclaimed periodic write, including a retry of that origin. A missing checker blocks the check. Never convert its failure into apply. An accepted claim proceeds to observation. See [all decision paths](design/rfc-009-execution-identity-and-native-inputs.md#decisions).

## Periodic checks (Continuous)

A Continuous stack may use its interval (`driftCheckInterval`) or calendar-based drift checks (`driftCheckSchedule`):

```yaml
spec:
  reconciliation:
    driftCheckSchedule:
      cron: "0 8,18 * * 1-5"
      timeZone: America/Sao_Paulo
```

These five cron fields mean 08:00 and 18:00 Monday to Friday in the named
IANA time zone. The controller evaluates only the current cron minute; there is
no backfill after downtime, suspension or a still-active execution at a slot.
Start time can be later because of controller queueing, dependencies or workflow
scheduling. The workflow must check the current state and policy rather than
trust a late trigger to represent an authorized change. Existing retry and
recovery behavior is unchanged. Do not configure both schedule and interval.

## Existing reconcile slot (no overrides)

An administrator creates one request slot with the **same name and namespace**
as the existing stack, pinned to its UID. Start with sequence zero:

Use Controller, CLI and CRDs v0.9.1 for this manifest. On 0.8.5 keep `iacstack.io/v1alpha1`.

```yaml
apiVersion: iacstack.io/v1beta1
kind: IaCStackReconcileRequest
metadata:
  name: network-uat
  namespace: platform-system
spec:
  stackUID: REPLACE_WITH_EXISTING_STACK_UID
  sequence: 0
```

Read the UID with `kubectl -n platform-system get iacstack network-uat -o jsonpath='{.metadata.uid}'`.
The UID cannot be changed; an administrator must reseed the slot if the stack
is intentionally replaced. Do not grant delegated clients create, delete, or
write access to the stack or approval resources. Grant `get` and `patch` on
only the existing slot, configured with a namespace-scoped Role and RoleBinding:

```yaml
rules:
  - apiGroups: [iacstack.io]
    resources: [iacstackreconcilerequests]
    resourceNames: [network-uat]
    verbs: [get, patch]
```

Read the current sequence and increase it to request a check, for example:

```bash
kubectl -n platform-system patch iacstackreconcilerequest network-uat \
  --type=merge -p '{"spec":{"sequence":1}}'
```

Repeat the same sequence when retrying delivery. Do not generate a new sequence
just because the API response was lost. Multiple increments while the stack
cannot start a check may be coalesced into one check for the latest sequence.
Independent producers must coordinate sequence allocation or use an
optimistic concurrency precondition when updating the same slot.

The request is independent of periodic drift checks. An external system may update its authorized request slot through Kubernetes; the controller does not subscribe to event buses or cloud events. It does not change the stack
spec, interrupt an active workflow, unblock a deleted or suspended stack, or
replace the existing retry procedure for failed or blocked intents. The
controller processes a pending slot under its existing eligibility rules. In OnDemand, an eligible Idle definition can also consume an increment of this pre-seeded slot; its acknowledgement still uses `lastReconcileRequest`, and the slot still carries no overrides. Continuous behavior and coalescing are unchanged. The accepted UID, sequence, timestamp and
workflow are recorded on the stack in `status.lastReconcileRequest`; read
the workflow and stack status to see the execution result, not just acceptance.
API server audit logs attribute writes to the actual authenticated identity.
The request does not accept a caller-supplied identity or cloud-event payload.

## Upgrade and verification

Apply the v0.8.5 CRDs before upgrading a deployed controller. Helm's CRD
install behavior is detailed in the [Helm lifecycle guide](../website/content/docs/operations/helm-lifecycle.md).
The controller needs read-only `get/list/watch` access to request slots in
the configured stack namespace. Use the v0.8.5 chart or updated Kustomize
manifests. Existing stacks need no spec changes or request slots.

Use the [isolated Kind suite](../tests/e2e/README.md) to qualify the controls
with each reference engine. AWS/EKS is not required for the trigger API itself.

## Correlate a request and its result

Use the structured controller event `stack.status.updated` to follow a reserved
execution. The controller logs the stack identity and execution `sequence`,
`workflowNamespace` and `workflow` (plus `workflowUID` once observed). Match these
fields across scheduling, waiting, and the terminal `executionResult`. Managed
approval adds a bounded `approvalState`; a generic workflow wait does not by
itself prove a human approval is pending.

For a delegated API request, match the request object's UID and
`spec.sequence` to `status.lastReconcileRequest.uid` and `.sequence` on the
stack. The acknowledgement binds a request to a named Workflow, not to a
successful outcome. If the current slot matches the target stack UID and its
sequence is greater than the acknowledged sequence (or has no acknowledgement
for its UID), it has not been accepted yet. Existing suspension, dependency,
and execution conditions explain holds; no order or deadline is promised.

Periodic executions additionally expose `status.execution.triggerSchedule`
(`Cron` or `Interval`) and `status.execution.scheduledFor` (UTC due time).
Compare the due time to `status.execution.scheduledAt` (actual reservation).
These fields describe a reserved execution, not a missed-slot history. Older
attempts and non-periodic triggers do not populate them. The logs and Kubernetes
Events do not include plan payloads, state, or approval tokens.

## Inspect one request

For individual operations, read the named record or a namespace-filtered list:

```sh
kubectl iacstack request event-001 -n platform-system -o json
kubectl iacstack requests -n platform-system --stack network-uat --phase Running
```

`status.execution.runRequest` may identify the current individual attempt. The `request` field in the existing `status` output below still describes the reconcile slot; it is not renamed or repurposed. Individual success does not mark the base Stack globally Verified. Detailed [request view and exit-code semantics](run-request-api.md#cli-submission-and-inspection) are separate from the slot diagnosis below.

```sh
kubectl iacstack status network-uat -n platform-system
kubectl iacstack status network-uat -n platform-system -o json
```

The command uses the current identity and needs only named `get` access to the
stack and its request slot. Grant `get` on `iacstacks` for the same
`resourceNames` as the slot in the example above. A stack read failure stops
the command. Reading the slot requires neither a fleet listing nor access to Argo.

### Public status contract

Use `-o json` for scripts and integrations. The human-readable view is a list of labeled values, including `STATE`, `DERIVED_REQUEST`, and `WORKFLOW` when it is known.
Exit code `0` means the CLI read the stack and produced a response, including
when approval is pending, the request is inaccessible or its state is
indeterminate. Invalid arguments return `2`. Failure to read or validate the
stack or write the response returns `5`.

`observedAt` is the UTC time of the query in RFC 3339 format. It is the
reference for `conditionAgeSeconds`. The stack condition last transitioned at
`conditionSince`, when available. Missing fields such as `driftPending` on
older objects represent unknown information.

`requestReadStatus` describes the request read used for this response.
`Found` means the CLI obtained a decodable slot, `NotFound` means the slot
was absent, `Forbidden` means Kubernetes denied access and `Error` covers
other read or decoding failures. A successful read can still yield an
indeterminate diagnosis, for example if the slot targets a previous stack UID.

The top-level `state` summarizes the stack using the [fleet rules](fleet-overview.md).
`request.state` is derived from separate, non-atomic reads of the slot and
stack. The CLI checks for stable evidence before attributing a wait. An
intervening acknowledgement takes precedence. No request grants approval
or technical authorization.

| `request.state` | Evidence |
| --- | --- |
| `NotFound` | No named slot exists. |
| `Forbidden` | Kubernetes denied the slot read. |
| `NotRequested` | The bound slot is still at sequence zero. |
| `Accepted` | The current slot UID and sequence match `lastReconcileRequest`. Check its Workflow separately for the outcome. |
| `WaitingForExecution` | An unaccepted request overlaps the identified attempt. |
| `Suspended`, `WaitingForDependencies` | A current controller condition reports the hold. |
| `Pending` | The sequence is unacknowledged. Eligibility and the next start time remain unknown. |
| `Indeterminate` | Evidence is incomplete, inconsistent or unavailable. Repeat the query before acting. |

`request.waitingFor` is an optional object identifying the blocking attempt
recorded in stack status. Its sequence belongs to the execution. Its namespace,
name and UID identify the recorded Workflow. The status command makes no
request to Argo and cannot confirm that the Workflow still exists.

### Execution and approval

`execution.phase` describes the displayed attempt independently of the request.

| Phase | Meaning |
| --- | --- |
| `Pending` | The controller reserved an attempt. |
| `Running` | Execution is in progress. |
| `Waiting` | The executor reported a wait, which can include a native Argo gate. |
| `AuthorizationRequested` | The executor requested technical authorization. |
| `Applying` | The controller observed the execution claim. |
| `Succeeded`, `Failed`, `Blocked`, `Cancelled` | The attempt ended successfully, failed, was blocked or was cancelled, respectively. |

`execution.approvalState` describes a managed human decision. The stack
summary shows `approval` for an unfinished waiting execution with a pending
gate and `approvalState` of `Pending`. Other recorded states include
`InvalidDecision`, `DecisionChanged`, `Accepted`, `Delivered`, `Expired` and
`Closed`. Acceptance of a decision can include a rejection. A missing field
provides no evidence of managed approval. Any `execution.policy` summary
belongs to the [identified attempt](iacstack-execution-contract.md#diagnóstico-opcional-de-política).

### Example responses

**B waiting for A with managed approval.** Request 2 has no assigned execution.
Execution 8 is still waiting for a human decision on request 1.

```json
{
  "namespace": "team", "name": "stack", "state": "approval",
  "condition": "ExecutionWaiting", "reason": "Waiting", "conditionCurrent": true,
  "workflow": {"namespace": "argo", "name": "work"},
  "observedAt": "2026-01-01T00:02:00Z", "requestReadStatus": "Found",
  "request": {
    "uid": "slot", "sequence": 2, "state": "WaitingForExecution",
    "waitingFor": {"sequence": 8, "namespace": "argo", "name": "work", "uid": "wf-a"}
  },
  "lastReconcileRequest": {"uid": "slot", "sequence": 1, "workflow": "work", "acceptedAt": "2026-01-01T00:00:00Z"},
  "execution": {"sequence": 8, "phase": "Waiting", "workflowUID": "wf-a", "approvalState": "Pending"}
}
```

**Waiting without managed approval.** The CLI can identify A even when
the Workflow reports only a generic wait.

```json
{
  "namespace": "team", "name": "stack", "state": "waiting",
  "condition": "ExecutionWaiting", "reason": "Waiting", "conditionCurrent": true,
  "workflow": {"namespace": "argo", "name": "work"},
  "observedAt": "2026-01-01T00:02:00Z", "requestReadStatus": "Found",
  "request": {
    "uid": "slot", "sequence": 2, "state": "WaitingForExecution",
    "waitingFor": {"sequence": 8, "namespace": "argo", "name": "work", "uid": "wf-a"}
  },
  "lastReconcileRequest": {"uid": "slot", "sequence": 1, "workflow": "work", "acceptedAt": "2026-01-01T00:00:00Z"},
  "execution": {"sequence": 8, "phase": "Waiting", "workflowUID": "wf-a"}
}
```

**Inaccessible request.** Exit code `0` preserves the available stack facts.
The CLI cannot establish whether a newer request exists.

```json
{
  "namespace": "team", "name": "stack", "state": "waiting",
  "condition": "ExecutionWaiting", "reason": "Waiting", "conditionCurrent": true,
  "workflow": {"namespace": "argo", "name": "work"},
  "observedAt": "2026-01-01T00:02:00Z", "requestReadStatus": "Forbidden",
  "request": {"state": "Forbidden"},
  "execution": {"sequence": 8, "phase": "Waiting", "workflowUID": "wf-a"}
}
```

An older receipt may refer to a different Workflow. Compare its name with
`workflow.name` before inspecting the current attempt. A newly created slot
has a new UID and its sequence starts independently. Other API clients can
derive the same view using these fields without writing status.

### Follow the current attempt

```sh
kubectl iacstack steps network-uat -n platform-system
kubectl iacstack logs network-uat -n platform-system --node NODE_ID
kubectl iacstack artifacts network-uat -n platform-system --node NODE_ID
kubectl iacstack artifacts network-uat -n platform-system --node NODE_ID --artifact policy-report
```

Each inspection reads the current stack and checks the Workflow namespace,
name and UID. Recheck the UID if reconciliation advanced between commands.
Use the exact node ID from `steps` to distinguish retries. These commands
require their existing [Workflow, Pod or artifact permissions](managed-approval.md).
No historical Workflow lookup is implied by a receipt.

## Development branch extensions

[Periodic drift remediation and delegated retry](design/rfc-005-007-development.md) add optional observations under Stack `status.execution` and CLI JSON `execution`. A deferred periodic correction may expose `nextAllowedWindow` in UTC. Consumers should read `retryEligible` and `retryBlockedReason` from the controller. A missing boolean means unknown. Request creation still requires Kubernetes authorization and fresh evidence at reservation. A terminal individual request never reopens.

## Individual check in development

The [RFC-008 check](design/rfc-008-dependency-impact.md) is a separate pinned read-only operation. A verified upstream change can request it on one subscribed edge. It does not consume the reconcile slot, grant apply, advance the drift schedule, or create a new downstream business operation. The normal scheduler still owns any governed remediation. [RFC-005](design/rfc-005-change-windows.md) covers deferral and retry provenance.

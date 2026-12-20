# Reconciliation triggers

The controller owns all triggers and starts the same registered Argo workflow.
Triggers never grant workflow authorization or human approval. A stack may
use its existing interval, or opt in to calendar-based drift checks:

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

## Permit an operator to request a check

An administrator creates one request slot with the **same name and namespace**
as the existing stack, pinned to its UID. Start with sequence zero:

```yaml
apiVersion: iacstack.io/v1alpha1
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

The request is orthogonal to periodic checks. It does not change the stack
spec, interrupt an active workflow, unblock a deleted or suspended stack, or
replace the existing retry procedure for failed or blocked intents. The
controller processes a pending request once the stack is ready and its
dependencies permit execution. The accepted UID, sequence, timestamp and
workflow are recorded on the stack in `status.lastReconcileRequest`; read
the workflow and stack status to see the execution result, not just acceptance.
API server audit logs attribute writes to the actual authenticated identity.
The request does not accept a caller-supplied identity or cloud-event payload.

## Upgrade and verification

Apply the candidate CRDs before upgrading a deployed controller. Helm's CRD
install behavior is detailed in the [Helm lifecycle guide](../website/content/docs/operations/helm-lifecycle.md).
The controller needs read-only `get/list/watch` access to request slots in
the configured stack namespace. Use the candidate chart or updated Kustomize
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

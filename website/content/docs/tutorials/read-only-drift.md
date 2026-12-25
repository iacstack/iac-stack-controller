---
title: Schedule read-only drift checks
description: Observe a pinned target periodically without authorizing remediation.
weight: 66
---

**Development preview.** Use an isolated, verified Continuous stack with an authorized check profile. The [manual drift lab]({{< relref "/docs/tutorials/manual-drift" >}}) exercises the default governed workflow and does not install a checker.

## Check the prerequisites

Use an updated IaCStack CRD **and** matching controllers before enabling this option. Older CRDs may prune unknown fields and older controllers may treat the timer as normal reconciliation. Drain any existing periodic run before switching, especially integrations without a claim handshake. A granted apply is allowed to finish.

```bash
kubectl config current-context
read -rp 'Namespace: ' NS
read -rp 'Stack: ' STACK
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq '{generation: .metadata.generation, observed: .status.observedGeneration,
       alias: .status.capabilities.alias, check: .status.capabilities.check,
       execution: (.status.execution | {sequence, workflowUID, result, closure}),
       receipt: .status.check, drift: .status.driftPending,
       lastCheck: .status.lastCheckTime, lastScheduled: .status.lastScheduledCheckTime}'
```

Require a current generation, a confirmed Ready execution and `check: true`. The platform must provide an independent digest-pinned checker, a dedicated service account with a pinned UID, disabled token mounting and no external write credentials. Restrict admission, network access and identity injection. Argo uses a separate executor. The capability flag describes the configured profile. It cannot prove runtime isolation or grant access.

On Argo, the executor may require its own service account token Secret to publish workflow results. Keep it out of the checker. The [isolated Kind fixture](https://github.com/iacstack/iac-stack-controller/tree/dev/adoption-dx/tests/e2e/adoption#scheduled-observation-after-the-local-opa-lab) illustrates that separation for a single resource.

## Choose the mode in the stack declaration

Merge this fragment into the authorized source of truth. Keep the existing inputs, alias and retry policy. For Cron, replace the interval with `driftCheckSchedule: {cron: "0 * * * *", timeZone: UTC}`. OnDemand does not accept a drift mode or schedule.

```yaml
spec:
  reconciliation:
    mode: Continuous
    driftCheckMode: ReadOnly
    driftCheckInterval: 30m
```

Only periodic occurrences use the isolated `IaCStackCheckRequest` path. Creation, changes of desired infrastructure, explicit reconciliation, individual operations and destruction retain their own authorization rules. An interval or Cron edit alone does not reserve an Apply on an established current definition. Read-only observation can run outside remediation windows. It cannot create a grant, approval, claim or mutable retry. A previously failed or interrupted mutable drift attempt requires explicit recovery before scheduling resumes.

## Verify the receipt

After a due occurrence, repeat the inspection above. Look for `status.check.trigger: DriftCheck`, the scheduled time, a request name and UID. The normal execution sequence stays unchanged. Use your authorized Kubernetes identity to inspect the same UID.

```bash
REQUEST=$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.check.name}')
kubectl -n "$NS" get iacstackcheckrequest "${REQUEST:?Missing receipt}" -o json |
  jq '{uid: .metadata.uid, operation: .spec.operation, target: .spec.stackRef,
       phase: .status.phase, reason: .status.reason, closure: .status.closure}'
```

Only a current, confirmed `ChangesDetected` or `NoChanges` updates `driftPending`. A positive observation requires a separately governed decision to remediate. A failed, stale, missing or unsupported check cannot clear a previous finding. `lastScheduledCheckTime` tracks cadence, including refusals. It is not evidence of a successful check.

Suspension and unresolved dependencies prevent new dispatches. Explicit checks take precedence. Busy slots, name conflicts, missing permissions and unsupported profiles surface as blocked checks with no fallback. A new occurrence uses a fresh receipt. The retry policy does not replay an isolated check. Keep active receipts and use the platform retention policy for completed ones. The latest check may later be replaced in status by a manual or dependency check.

To stop scheduling, remove the interval or Cron while retaining `ReadOnly`. Removing the mode while keeping a timer, or setting `Reconcile`, enables the normal workflow again, including possible mutation under the applicable policy. Drain or disable the timer before rolling back.

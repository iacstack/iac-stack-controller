---
title: Schedule and request reconciliation
linkTitle: Reconciliation triggers
description: Configure periodic reconciliation or request a check through the Kubernetes API.
weight: 62
---

IaC Stack can schedule checks of a declared intention or accept an external request. The controller decides when to start the registered workflow; that workflow performs the check and applies its governance rules. A trigger is not an approval or permission to apply.

Use a compatible Kubernetes cluster with IaC Stack Controller, Argo Workflows and an existing stack whose workflow implements the desired check. Select the authorized context and namespace for the stack.

## 1. Choose a schedule

For a Continuous stack, configure one periodic schedule in its existing YAML. For example, to trigger checks at 08:00 and 18:00 Brasília time on weekdays:

```yaml
spec:
  reconciliation:
    driftCheckSchedule:
      cron: "0 8,18 * * 1-5"
      timeZone: America/Sao_Paulo
```

This is a fragment of the stack's declaration, not a complete manifest. Choose either a calendar schedule or an interval, for example:

```yaml
spec:
  reconciliation:
    driftCheckInterval: 24h
```

Commit the change if your stack is GitOps-managed. The controller observes the schedule; the execution may wait for dependencies, suspension or another attempt. Missed calendar slots are not backfilled. The workflow decides whether to report drift, request approval or correct it.

## 2. Request another check via Kubernetes API

For a stack with a request slot already provisioned by the platform, request a new check by incrementing its sequence. The platform creates `IaCStackReconcileRequest` once in the stack namespace, under the same name as the stack, bound to its UID.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: network-uat
  namespace: platform-system
spec:
  stackUID: REPLACE_WITH_CURRENT_STACK_UID
  sequence: 0
```

The platform must replace the placeholder with the actual UID, create the request once, and grant the requesting identity only the necessary permissions. See the [API contract and RBAC](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md).

For an existing slot with sequence 0, an authorized client can request check 1:

```bash
kubectl -n platform-system get iacstackreconcilerequest network-uat -o yaml
kubectl -n platform-system patch iacstackreconcilerequest network-uat \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl iacstack status network-uat -n platform-system
```

Use the next sequence from your actual slot; multiple producers must coordinate or use a concurrency precondition. Repeat the same sequence when retrying delivery. A request acknowledges intent to check, not success; pending requests can coalesce. Never delete or reseed a slot merely to force another run.

## 3. Select the right kind of trigger

| Need | Use |
| --- | --- |
| Continuous reconciliation at a regular interval | driftCheckInterval |
| Scheduled time in a chosen timezone | driftCheckSchedule |
| Recheck the same declared intent after an external event | IaCStackReconcileRequest |
| A separately tracked, parameterized operation | [OnDemand and run requests]({{< relref "/docs/tutorials/ondemand-day2" >}}) (v0.5.0) |

An external integration receives its event, authenticates and authorizes the request, then calls the Kubernetes API. The controller is not an event bus and accepts neither an event payload nor additional permission via a reconcile slot. The individual request contract is separate; its version and prerequisites are documented in the [API reference]({{< relref "/docs/reference/run-requests" >}}).

[Inspect stack status]({{< relref "/docs/operations/troubleshooting" >}}) · [Configure governance]({{< relref "/docs/operations/approval" >}})

## Operational caveats observed in v0.6.0

A scheduled `DriftCheck` trigger does not imply a read-only execution. With `capabilities.check: false`, the EKS manual workflow still ran a full plan/approval pipeline. Changing or removing `driftCheckInterval` changed the intent hash and started another GitOps execution; removing it also cancelled a waiting attempt in the observed lab. Treat schedule changes as potentially execution-triggering until a fix is qualified. `execution.sequence` identifies successive executions, not the retry count; inspect `execution.attempt` and `retryPolicy.maxRetries` separately.

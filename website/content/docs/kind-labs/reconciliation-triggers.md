---
title: Reconciliation triggers in Kind
description: Observe a scheduled check and request one through the Kubernetes API.
weight: 20
---

**Local · No AWS · Direct apply with Kind complete** Allow at least a few minutes for the scheduled check.

Start with the [direct apply guide for Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}) and wait until its `hello-stack` ConfigMap exists. This exercise uses the default Continuous mode and triggers the same direct workflow twice in different ways. You do not need the IaC Stack CLI to complete it.

## 1. Request a run through the API

Use the disposable cluster from the quickstart. A request slot belongs to one stack UID. Create it once and start at sequence zero:

```bash
CTX=kind-iacstack-quickstart
NS=platform-system
STACK=hello-stack
STACK_UID=$(kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID" && kubectl --context "$CTX" -n "$NS" create -f - <<EOF
apiVersion: iacstack.io/v1alpha1
kind: IaCStackReconcileRequest
metadata:
  name: $STACK
  namespace: $NS
spec:
  stackUID: $STACK_UID
  sequence: 0
EOF
```

Use sequence `1` for a newly created slot:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstackreconcilerequest "$STACK" \
  --type=merge -p '{"spec":{"sequence":1}}'
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -w \
  -o 'custom-columns=NAME:.metadata.name,ACCEPTED:.status.lastReconcileRequest.sequence,WORKFLOW:.status.execution.workflow'
```

When `ACCEPTED` reaches `1`, the controller has accepted the request and associated a Workflow with it. This is not an approval or proof of success. Stop the watch with Ctrl+C. If you repeat the exercise on an existing slot, read its sequence and increment it once; retry an uncertain API response with the same sequence. A webhook receiver or other external client can make the same request with scoped Kubernetes access. The controller does not subscribe to event buses.

## 2. Observe a scheduled check

Wait for the requested workflow to finish. For this lab only, replace the interval with a cron schedule every two minutes:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null,"driftCheckSchedule":{"cron":"*/2 * * * *","timeZone":"Etc/UTC"}}}}'
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" -w \
  -o 'custom-columns=NAME:.metadata.name,TRIGGER:.status.execution.triggerSchedule,SCHEDULED:.status.execution.scheduledFor'
```

The spec edit can itself start a normal reconciliation. Wait for a later row showing `Cron` and a due time. A slot can be skipped while a workflow is active, so the next run is not an exact timer. Stop the watch, then remove the test schedule:

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"reconciliation":{"driftCheckSchedule":null}}}'
```

A trigger asks for a check. It does not bypass authorization, approval, or the policy in the registered workflow. The [status and troubleshooting guide]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) explains how to inspect a pending or accepted request with the optional plugin.

**Next:** [Reuse an existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}).

For the workflow that waits for individual operations instead of automatic create/edit/drift checks, use [Day2 OnDemand]({{< relref "/docs/tutorials/ondemand-day2" >}}). Its immutable [RunRequest contract]({{< relref "/docs/reference/run-requests" >}}) is separate from the coalescing slot in this lab.

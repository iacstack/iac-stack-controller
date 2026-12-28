---
title: Test periodic drift with manual approval
description: Change one annotation in Kind and review the OpenTofu repair.
weight: 65
---

For this OpenTofu exercise, create a separate Kind cluster with `kind create cluster --name iacstack-manual --wait 2m` and choose Argo in the Kubernetes guide.

**v0.8.5** Continue in the original [Argo Kind session]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#verified) after verifying creation. For EKS, follow the tag exercise in [Argo]({{< relref "/docs/eks-labs/s3" >}}#cleanup) or [Tekton]({{< relref "/docs/getting-started/tekton-eks" >}}#verified).

## 1. Confirm your lab {#baseline}

**Kind only** — expect `kind-iacstack-manual` and `Hello from Kind`.

```bash
CTX=kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl config current-context
kubectl --context "$CTX" -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

Confirm `Verified` and `Confirmed`. Record the UID, generation and execution sequence.

```bash
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack status "$STACK" -n "$NS"
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o custom-columns=UID:.metadata.uid,GEN:.metadata.generation,SEEN:.status.observedGeneration,HASH:.status.execution.intentHash
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o jsonpath='{.spec.reconciliation}{"\n"}{.status.capabilities}{"\n"}'
```

Require `GEN` equal to `SEEN`, `managedApproval: true`, `reviewDigest: true` and `ControllerClaimV1`. A false `check` capability concerns separate read-only requests. A scheduled `DriftCheck` can still run the full workflow with approval before apply.

## 2. Enable the interval and check a clean run

Use two minutes only in this lab. The interval starts at the previous finish, so a check can already be due. Changing it should preserve the hash and avoid a new `GitOps` execution.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"2m"}}}'
kubectl iacstack status "$STACK" -n "$NS"
```

Wait for the first scheduled run. Verify `DriftCheck`, `Interval` and `NoChanges` without approval or claim. If another trigger appears, investigate before editing the resource.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.trigger}'=DriftCheck --timeout=4m
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" \
  -o custom-columns=TRIGGER:.status.execution.trigger,SCHEDULE:.status.execution.triggerSchedule,RESULT:.status.execution.reason
```

## 3. Change one field outside the stack

Change only the message before the next interval.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n iacstack-quickstart patch serviceaccount hello-stack \
  --type merge -p '{"metadata":{"annotations":{"message":"Drift lab"}}}'
```

## 4. Disable the schedule while approval is pending

Wait for a new `DriftCheck`. Save the sequence, workflow UID, plan ID and preview digest privately. Stop if the workflow is already applying or a different operation is waiting.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=7m
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
```

Remove only the interval. Repeat the reads until `GEN` matches `SEEN`. Expect the same pending execution, plan and digest. The schedule change stops future launches and leaves this decision open.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null}}}'
kubectl -n "$NS" get iacstack "$STACK" -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 5. Decide and verify

Check the steps and plan logs. Use the exact step name shown by `steps`.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

Review the new plan before deciding. Respect any remediation window. Approval still requires controller authorization and a runner claim before apply.

**Kind** — repeat [review and decision]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#review) for message restoration alone. After completion expect `Hello from Kind` on approval or `Drift lab` on rejection.

```bash
kubectl --context kind-iacstack-manual -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

Check `kubectl iacstack status "$STACK" -n "$NS"` again after two minutes. Confirm the timer stopped. Once the execution finishes, remove this disposable cluster with `kind delete cluster --name iacstack-manual`.

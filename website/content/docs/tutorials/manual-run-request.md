---
title: Send an individual RunRequest
description: Check a request without changes, an invalid input and a manually approved message change.
weight: 66
---

**Candidate exercise, pending qualification.** Use a fresh [Kind]({{< relref "/docs/getting-started/quickstart" >}}) or [EKS]({{< relref "/docs/eks-labs" >}}) lab with the same candidate controller, CLI and runner. The v0.6.0 controller can launch an extra GitOps execution. The v0.4.0 runner cannot read `intent.runRequest`. This test uses Kubernetes directly. EventBridge delivery needs separate testing.

## 1. Check the target and permissions

Approve creation. Complete **only** [step 1 of the drift tutorial]({{< relref "/docs/tutorials/manual-drift" >}}#baseline) in the same terminal. Keep `CTX`, `STACK` and `NS`. Leave scheduling disabled and record the stack UID, generation and execution sequence. On EKS, use the original state PVC and Pod Identity. Charges apply.

Use an isolated namespace and a target explicitly authorized for you. Namespace-wide create permission may cover other stacks. Expect two `yes` responses.

```bash
kubectl config current-context
kubectl -n "$NS" auth can-i create iacstackrunrequests.iacstack.io
kubectl -n "$NS" auth can-i get iacstackrunrequests.iacstack.io
```

## 2. Run once without overrides

The CLI captures the stack UID, generation and revision annotation. Keep the unique request name for this event. A successful submission means Kubernetes stored the immutable request. A real change can still require approval.

```bash
REQUEST="manual-run-$(date -u +%Y%m%d%H%M%S)"
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack run "$STACK" -n "$NS" --name "$REQUEST"
```

Repeat the reads until the request finishes. On uncertain submission, inspect the same name before retrying. Stop if the plan contains unexpected changes.

```bash
kubectl iacstack request "$REQUEST" -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstackrunrequest "$REQUEST" -o jsonpath='{.spec.stackRef}{"\n"}{.status.workflow}{"\n"}'
```

Expect `Succeeded / NoChanges`, `Confirmed`, trigger `RunRequest` and exactly one new sequence. Compare the stack UID and generation to your original values and the workflow UID to the receipt. Check again after reconciliation. A new `GitOps` sequence without another cause fails this test. The request identity can change the execution hash.

## 3. Try a protected input

Use dummy data. `event_source` contains the protected term `source`. A separate admission policy may deny creation earlier. Record that result separately.

```bash
BAD="$REQUEST-invalid"
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack run "$STACK" -n "$NS" --name "$BAD" --input event_source=sample-only
```

Look for `Rejected / InvalidOverrides` and `NotStarted`. The message should identify the key and omit its value. The stack sequence must stay unchanged. See the [override rules]({{< relref "/docs/reference/run-requests" >}}).

```bash
kubectl iacstack request "$BAD" -n "$NS"
kubectl -n "$NS" get iacstackrunrequest "$BAD" -o jsonpath='{.status.closure}{" "}{.status.message}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 4. Kind only — approve a temporary message

Skip to cleanup on EKS. In the disposable Kind lab, the stack owner can allow a single value for the existing `message` input. This separate declarative edit requires patch permission. Stop if the stack already has override rules.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n platform-system patch iacstack hello-stack \
  --type merge -p '{"spec":{"allowedOverrides":{"message":{"enum":["Day two"]}}}}'
```

A normal GitOps execution may start. Wait for `GEN` equal to `SEEN` and a ready stack. The CLI will read the new generation. A request targeting the old generation is stale.

```bash
kubectl -n platform-system get iacstack hello-stack -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl iacstack status hello-stack -n platform-system
```

Submit a new request and follow its receipt.

```bash
CHANGE="$REQUEST-message"
test "$(kubectl config current-context)" = kind-iacstack-manual &&
  kubectl iacstack run hello-stack -n platform-system --name "$CHANGE" --input "message=Day two"
kubectl iacstack request "$CHANGE" -n platform-system
```

Wait for the pending decision. Confirm the request name and UID before reviewing logs.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
```

Repeat the [Kind review and decision]({{< relref "/docs/getting-started/quickstart" >}}#review) for the plan changing only the ServiceAccount message to `Day two`. The input rule still requires approval, controller authorization and the runner claim. After apply expect `Succeeded / Verified` on the receipt.

```bash
kubectl iacstack request "$CHANGE" -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

The declared value remains `Hello from Kind`. Continuous reconciliation can propose a second plan to restore it. Review and approve that plan separately with its own ID. Verify the restored annotation. Investigate any uncertain apply before recovery.

## 5. Keep receipts and clean up

Record request names and UIDs, workflow UID, sequence, attempt and result privately. Current logs can move to a later execution. `DERIVED_REQUEST` describes a separate reconcile slot. Keep receipts for deduplication. Never delete a running or uncertain request to cancel it.

After all attempts close, follow [Kind cleanup]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS cleanup]({{< relref "/docs/eks-labs/manual-cleanup" >}}). The AWS group requires its own approved destroy plan.

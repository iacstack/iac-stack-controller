---
title: Reject a plan or troubleshoot Kind
description: Confirm that rejection prevents apply and inspect a stalled run.
weight: 12
---

Use the [Kind preview]({{< relref "/docs/getting-started/quickstart" >}}) in the same terminal. Wait for the v0.7.0 release before trying this lab.

## Reject a pending change

Complete the [plan review]({{< relref "/docs/getting-started/quickstart" >}}#review). Stop **before approval**. If you already approved, use a new lab to test rejection. Verify both IDs and reject within one hour.

```bash
set -e
test "$(kubectl config current-context)" = kind-iacstack-manual
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack reject hello-stack -n platform-system --plan-id "$PLAN_ID"
```

Wait for `ApprovalRejected`. For a rejected creation, the last command should print nothing. For an update, verify that the previous value remains.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

Both decisions create an `IaCStackApproval` for a specific plan. Approval still requires controller authorization and a runner claim before apply. After rejection, follow [Kind cleanup]({{< relref "/docs/getting-started/quickstart" >}}#cleanup).

## Inspect a run {#diagnostics}

Check the context first. Expect `kind-iacstack-manual`. List the stacks and review artifacts from the current execution.

```bash
kubectl config current-context
kubectl iacstack list -n platform-system
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack artifacts hello-stack -n platform-system
```

**Missing plan or different ID** — return to [review]({{< relref "/docs/getting-started/quickstart" >}}#review) and read the current plan. Never reuse a previous decision. In Kind the review text is in the Workflow. No Argo login is required.

**Pending pod** — check the default StorageClass. Expect a persistent 1 Gi claim named `iacstack-kind-state` and a temporary 1 Gi claim for the active workflow. Keep the state volume while the resource exists.

```bash
kubectl get storageclass
kubectl -n argo-workflows get pods,pvc
kubectl -n platform-system describe iacstack hello-stack
```

**Claim failed** — check the runner identity and its permission to create claims. Expect `yes` from a lab administrator allowed to impersonate the runner.

```bash
kubectl -n platform-system get rolebinding iacstack-quickstart-claim
kubectl -n platform-system auth can-i create iacstackclaims.iacstack.io \
  --as=system:serviceaccount:argo-workflows:iacstack-quickstart
```

Keep raw logs private. For other scenarios, use separate labs for [direct apply]({{< relref "/docs/kind-labs/direct-apply" >}}) or [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}).

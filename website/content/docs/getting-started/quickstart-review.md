---
title: Reject a plan or troubleshoot Kind
description: Confirm that rejection prevents apply and inspect a stalled run.
weight: 12
---

Use the [Kind quickstart]({{< relref "/docs/getting-started/quickstart" >}}) with Argo Workflows or Tekton Pipelines. The commands below use `web-stack` in the `iacstack-quickstart` namespace.

## Reject a pending change

Complete the [plan review]({{< relref "/docs/getting-started/quickstart" >}}#review). Stop **before approval**. If you already approved, use a new lab to test rejection. Replace `PLAN_ID` with the reviewed plan ID and reject within one hour.

```bash
kubectl config current-context
```

Stop if this is not the test context.

```bash
kubectl iacstack reject web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Wait for `ApprovalRejected`. For a rejected creation, the last command should print nothing. For an update, verify that the previous value remains.

```bash
kubectl -n iacstack-quickstart wait iacstack/web-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl -n iacstack-quickstart get iacstack web-stack -o jsonpath='{.status.result.reason}{"\n"}'
kubectl -n iacstack-quickstart get deployment iacstack-demo --ignore-not-found
```

Both decisions create an `IaCStackApproval` for a specific plan. Approval still requires controller authorization and a runner claim before apply. After rejection, follow [Kind cleanup]({{< relref "/docs/getting-started/quickstart" >}}#cleanup).

## Inspect a run {#diagnostics}

Check the context first. On Kind, expect `kind-iacstack-quickstart`. Otherwise confirm the selected test context. List the stacks and review artifacts from the current execution.

```bash
kubectl config current-context
kubectl iacstack list -n iacstack-quickstart
kubectl iacstack status web-stack -n iacstack-quickstart
kubectl iacstack steps web-stack -n iacstack-quickstart
kubectl iacstack artifacts web-stack -n iacstack-quickstart
```

**Missing plan or different ID** — return to [review]({{< relref "/docs/getting-started/quickstart" >}}#review) and read the current plan. Never reuse a previous decision. Argo stores the plan in the Workflow and Tekton in a Secret. For Tekton, replace `argo` with `tekton` in the diagnostics below, including the ServiceAccount identity.

**Pending pod** — check the default StorageClass. Expect a persistent 1 Gi claim named `iacstack-kind-state` and a temporary 1 Gi claim for the active workflow. Keep the state volume while the resource exists.

```bash
kubectl get storageclass
kubectl -n argo get pods,pvc
kubectl -n iacstack-quickstart describe iacstack web-stack
```

**Claim failed** — check the runner identity and its permission to create claims. Expect `yes` from a lab administrator allowed to impersonate the runner.

```bash
kubectl get clusterrolebinding iacstack-quickstart-claim-argo
kubectl -n iacstack-quickstart auth can-i create iacstackclaims.iacstack.io \
  --as=system:serviceaccount:argo:iacstack-runner
```

Keep raw logs private. For other scenarios, use separate labs for [direct apply]({{< relref "/docs/kind-labs/direct-apply" >}}) or [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}).

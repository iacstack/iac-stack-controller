---
title: OPA decisions on Kind
archiveVersion: v0.8.5
weight: 30
---

**Historical lab.** Keep the pinned versions together. For a new installation use the [Quickstart]({{< relref "/docs/getting-started" >}}).

For this OpenTofu exercise, create a separate Kind cluster with `kind create cluster --name iacstack-manual --wait 2m`.

**v0.8.5.** Start in a new, isolated lab. The workflows share a stack name and state volume. Never switch templates on an existing stack to try this exercise.

The runner checks out the module and [Rego policy](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/consumer/policies/policy.rego) at the same commit. It classifies the saved plan and passes only the operation, exit code, deletion count and risk mode to OPA. A user can add a veto (`policy: deny`). They cannot request automatic approval. An unknown decision or evaluation error stops the workflow.

The template owns the checkout and checks the revision, state binding and saved plan digest before claiming authorization to apply. A normal empty plan returns `NoChanges`.

## 1. Prepare the lab

Follow steps 1–3 of the [Helm guide]({{< relref "/docs/getting-started/helm" >}}).

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/opa-pvc.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-kind-opa-pvc
```

## 2. Submit the stack

Expect `workflowRef.name` to select `iacstack-kind-opa-pvc` by its exact name. Stop on a missing template or a permission error.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/opa-pvc-stack.yaml
```

The single planned creation of `hello-stack` with token automount off and message `Hello from Kind` takes the `AutoApply` route.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step policy
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Expect `Verified` and `Hello from Kind false`.

## 3. Check denial

As the operator, add an explicit veto. Even a no-op plan is blocked. Require `PolicyDenied` and verify the resource is unchanged.

```bash
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"inputs":{"policy":"deny"}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.result.reason}'=PolicyDenied --timeout=10m
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step policy
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

## 4. Review a change

Remove the veto and change only the message. Wait for `Pending`. Review the new plan. It should update the one annotation.

```bash
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"inputs":{"policy":null,"message":"Reviewed in Kind"}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n "$NS"
```

Only approve after review. If you decline, [reject instead]({{< relref "/docs/getting-started/quickstart-review" >}}) using the same IDs. The existing ServiceAccount must retain its original message.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

After approval expect `Reviewed in Kind false`.

## Clean up

Once the execution finishes, remove this disposable cluster with `kind delete cluster --name iacstack-manual`.

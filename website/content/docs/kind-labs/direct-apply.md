---
title: Direct apply on Kind
archiveVersion: v0.8.5
weight: 20
---

**Historical lab.** Keep the pinned versions together. For a new installation use the [Quickstart]({{< relref "/docs/getting-started" >}}).

For this OpenTofu exercise, create a separate Kind cluster with `kind create cluster --name iacstack-manual --wait 2m`.

**v0.8.5.** Start in a new, isolated lab. The workflows share a stack name and state volume. Never switch templates on an existing stack to try this exercise.

Direct applies any planned change **without human review**, including destruction. Use it only when the workflow and all authorized requests can be trusted to change the lab. For a human decision use the manual quickstart.

The template owns the checkout and checks the revision, state binding and saved plan digest before claiming authorization to apply. A normal empty plan returns `NoChanges`.

## 1. Prepare the lab

Follow steps 1–3 of the [Helm guide]({{< relref "/docs/getting-started/helm" >}}).

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl apply -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/direct-pvc.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-kind-direct-pvc
```

## 2. Submit the stack

Expect `workflowRef.name` to select `iacstack-kind-direct-pvc` by its exact name. Stop on a missing template or a permission error.

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab/direct-pvc-stack.yaml
```

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Expect `Verified` and `Hello from Kind false`.

## Clean up

Once the execution finishes, remove this disposable cluster with `kind delete cluster --name iacstack-manual`.

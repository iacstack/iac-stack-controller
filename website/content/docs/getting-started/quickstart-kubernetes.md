---
title: Quickstart on existing Kubernetes
description: Use OpenTofu and manual approval in an isolated test cluster you already have.
weight: 9
---

**v0.7.0 preview.** Wait for qualification and publication of the plugin, chart and runner. This lab creates a ServiceAccount in Kubernetes. It needs no cloud identity. Storage and nodes may incur charges.

Use a dedicated test cluster, local or managed. AKS, EKS and GKE are examples of environments to evaluate. Provider qualification is pending. For a real EC2 security group, use the [EKS sandbox]({{< relref "/docs/eks-labs" >}}).

## 1. Verify the target

[Install the plugin]({{< relref "/docs/getting-started/install-cli" >}}). Use Helm 3+, Linux AMD64 nodes and permission to install CRDs and RBAC. Allow outbound access to GitHub, GHCR, Argo and OpenTofu providers. Use sample data only. Workflow readers can see the plan.

Use one Bash terminal and a dedicated kubeconfig. Confirm the exact context before installing anything. Stop on any error.

```bash
set -e
CTX=$(kubectl config current-context)
echo "$CTX"
kubectl get nodes
kubectl get storageclass
IN_USE=$(kubectl get namespace argo-workflows platform-system iacstack-quickstart --ignore-not-found -o name)
test -z "$IN_USE"
kubectl get crd -o name
```

Require Ready nodes and a default StorageClass for two 1 Gi volumes. **Stop** if any of these namespaces already exists (`argo-workflows`, `platform-system`, `iacstack-quickstart`). Require a cluster free of Argo Workflows or IaC Stack CRDs. Use [Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}}) if the cluster is shared.

## 2. Install Argo and the controller

Argo runs the steps. Wait for `deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

The [values file](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-values.yaml) registers the `manual-lab` alias. Wait for `deployed` again.

```bash
VERSION=v0.7.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Request a ServiceAccount

Register the [workflow and permissions](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-manual.yaml). The [stack](https://github.com/iacstack/iac-stack-controller/blob/6d0a51846f2ab55567024f41787052d45f0d24e0/website/static/examples/kind-lab/quickstart-stack.yaml) selects a pinned [OpenTofu module](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/kind-lab/pvc-module/main.tf). Wait for `Pending`.

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Check the waiting execution. The last command should print nothing.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

## 4. Review and approve {#review}

Save fresh IDs before each review. The plugin verifies the digest through Kubernetes.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

For creation expect `1 to add, 0 to change, 0 to destroy`. Check `hello-stack`, `Hello from Kind` and automatic token mounting disabled. For a destroy plan expect only this account to be removed.

Confirm both IDs still match. Approve only this plan within one hour. If either check fails, stop and review again.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

To decline, replace only `approve` with `reject`. A rejected destroy keeps the resource and its state. Stop and preserve the lab.


## 5. Verify the resource {#verified}

Expect `Verified` and `Hello from Kind false`. The example shares its message with Kind. State stays on the `iacstack-kind-state` PVC. The workflow uses a separate temporary volume.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

## 6. Destroy and clean up {#cleanup}

`Retain` leaves the resource behind if you delete only the stack. Request destruction using the same cluster and state.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system patch iacstack hello-stack --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Repeat [review and approval](#review) with the **new** IDs. Expect `0 to add, 0 to change, 1 to destroy`. Approve only removal of `hello-stack`. Return here immediately after the decision.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=5m
kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.reason}{"\n"}'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

Proceed only after `Destroyed`, `Verified` and an absent ServiceAccount. On failure or uncertainty keep the stack, PVC and permissions. Confirm these namespaces still belong exclusively to this lab.

Save any evidence you need. Removing the completed workflows for this stack releases their pods and logs before the PVC is deleted.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.result}:{.status.execution.reason}')" = Destroyed:Verified
TARGET=$(kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found -o name)
test -z "$TARGET"
STACK_UID=$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl -n platform-system delete iacstack hello-stack
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-kind-state --timeout=2m
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
```

Remove only the namespaces created here. Keep the cluster and shared CRDs. Check for retained disks with the storage owner. Billing may continue until they are released.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl delete namespace iacstack-quickstart platform-system argo-workflows
kubectl get namespace iacstack-quickstart platform-system argo-workflows --ignore-not-found
```

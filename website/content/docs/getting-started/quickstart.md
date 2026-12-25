---
title: Quickstart with Kind
description: Review an OpenTofu plan and approve a local ServiceAccount without AWS.
weight: 10
---

**v0.7.0 preview.** Wait for qualification and publication of the plugin, chart and runner. Use sample data only. Workflow readers can see the plan.

[Install the plugin]({{< relref "/docs/getting-started/install-cli" >}}). Keep Bash open. You need Docker running, Kind, Helm 3+ and internet access. Stop on any error.

## 1. Create the cluster

Run `kind get clusters`. Stop if `iacstack-manual` exists. Use a separate kubeconfig. Check for a default StorageClass.

```bash
set -e
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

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
kubectl apply -f "$LAB/quickstart-manual.yaml"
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

Save both IDs before reading the plan. The plugin verifies the digest through Kubernetes.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

Expect `1 to add, 0 to change, 0 to destroy`. Check `hello-stack`, `Hello from Kind` and automatic token mounting disabled. You can [reject instead]({{< relref "/docs/getting-started/quickstart-review" >}}).

Confirm both IDs still match. Approve only this plan within one hour. If either check fails, stop and review again.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Verify and clean up {#verified}

Expect `Verified` and `Hello from Kind false`. [Troubleshoot or inspect artifacts]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

### Delete the lab {#cleanup}

Before deleting, you can try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Delete only this disposable cluster. Its state volume will be lost. Confirm it disappears from the list.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

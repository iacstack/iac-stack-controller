---
title: Argo Quickstart · Kubernetes with PVC
description: Use OpenTofu and manual approval in an isolated test cluster you already have.
weight: 9
---

**v0.8.0** Use the plugin, chart, runner and manifests from this release. Stop if any matching file is missing.

You will review an OpenTofu plan and decide whether to create the `hello-stack` ServiceAccount in `iacstack-quickstart`. You can do this with kubectl. Workflow readers can see the plan, so use sample data only.

## 1. Prepare your session

Use Bash on Linux or WSL x86-64 in an empty directory. Keep the same terminal open and stop on any error. Install kubectl, Helm 3+, unzip and sha256sum first. You can skip Go, a repository checkout and the Argo CLI.

Use a dedicated, disposable test cluster and kubeconfig. You need Linux AMD64 nodes, permission to install CRDs, RBAC and charts, and access to GitHub, GHCR, Argo images and OpenTofu providers. Storage and nodes may incur charges. Verify dynamic provisioning with the default StorageClass before starting. For a real EC2 security group, use the [EKS · S3]({{< relref "/docs/eks-labs/s3" >}}).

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

Confirm the expected context, Ready nodes and a default StorageClass for two 1 Gi volumes. Stop if Argo Workflows or IaC Stack CRDs or the namespaces `argo-workflows`, `platform-system` or `iacstack-quickstart` already exist. For a shared cluster, use [a new Kind lab]({{< relref "/docs/getting-started/quickstart" >}}) instead.

### Install the plugin

Save both files from [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) in this directory. Stop if either is missing.

- `kubectl-iacstack-v0.8.0-linux-amd64.zip`
- `kubectl-iacstack-SHA256SUMS`

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Both lines must match the digest in the release. Extract the executable and notices into a fresh directory and put it first on PATH.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
kubectl iacstack --help
```

Expect one `kubectl-iacstack` and version `kubectl-iacstack v0.8.0`. Resolve duplicates before proceeding.

## 2. Install Argo and the controller

Argo runs the workflow in `argo-workflows`. Wait for Helm to report `deployed`.

```bash
test "$(kubectl config current-context)" = "$CTX"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

The [controller values](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-values.yaml) watch stacks in `platform-system` and allow native templates in `argo-workflows` with the `iacstack-quickstart` runner account. Restrict template writes to trusted administrators.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
REF=v0.8.0
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Wait for `deployed` before continuing.

## 3. Inspect and register the workflow

**Generate your own workflow:** the [CLI generation walkthrough]({{< relref "/docs/getting-started/generate" >}}) demonstrates generation and offline contract validation for Argo and Tekton. In this 0.8.0 live Argo lab, use the release template and its matching profile as shown below. A generated workflow requires its own compatible runner, kit, backend and profile; do not substitute it into the tested lab.

Review the [workflow and permissions](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-manual.yaml). This creates the runner account, scoped roles for workflow results, ServiceAccounts and execution claims, the persistent `iacstack-kind-state` volume and the `iacstack-kind-review` WorkflowTemplate. The saved plan uses a separate temporary volume.

To see the complete manifest you will apply, expand the YAML below.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl create -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Expect the template name and `yes`.

## 4. Submit the stack intent

Read the complete [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-stack.yaml) below. `workflowRef.name` selects the template directly. `sourceRef` pins the [OpenTofu module](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/pvc-module/main.tf) to a commit the runner checks. `inputs.message` becomes the ServiceAccount annotation. `Retain` means deleting the stack alone leaves the resource in place.

To see the complete intent before submitting it, expand the YAML below.

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

Wait for `Pending`. Check the steps and plan logs. The final command should print nothing because the requested account does not exist yet.

```bash
kubectl iacstack status hello-stack -n platform-system
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found
```

## 5. Review and approve the plan {#review}

Capture the current workflow UID and plan ID. The plugin verifies the review digest using Kubernetes. No Argo Server credentials are needed.

```bash
WORKFLOW_UID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan hello-stack -n platform-system
```

For creation, expect `1 to add, 0 to change, 0 to destroy`. Check the name `hello-stack`, namespace `iacstack-quickstart`, message `Hello from Kind` and `automount_service_account_token = false`.

### Decide once {#decision}

To reject, replace only `approve` with `reject` in the last line. A rejected destroy preserves the resource and state. Keep the stack, volumes and permissions.

**Approve only the change you reviewed**, within one hour. The checks below stop if your context, execution or plan changed. If that happens, start the review again.

```bash
test "$(kubectl config current-context)" = "$CTX"
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack hello-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve hello-stack -n platform-system --plan-id "$PLAN_ID"
```

Expect an `IaCStackApproval`. The controller must still authorize the operation and the runner must claim it before using the saved plan.

## 6. Verify the resource {#verified}

Expect `Verified` and `Hello from Kind false`. Inspect the plan and steps if these values differ. Keep logs private.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
kubectl -n argo-workflows get pvc iacstack-kind-state
```

## 7. Optional drift, destroy and cleanup {#cleanup}

The optional drift exercise has a separate guide on [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) and [EKS/S3]({{< relref "/docs/eks-labs/s3" >}}). Do not copy another environment’s context into this cluster. Here, continue directly to governed destruction.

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

---
title: Argo Quickstart · Kind with PVC
description: Review an OpenTofu plan and approve a local ServiceAccount without AWS.
weight: 10
---

**v0.8.0** Use the plugin, chart, runner and manifests from this release. Stop if any matching file is missing.

You will review an OpenTofu plan and decide whether to create the `hello-stack` ServiceAccount in `iacstack-quickstart`. You can do this with kubectl. Workflow readers can see the plan, so use sample data only.

## 1. Prepare your session

Use Bash on Linux or WSL x86-64 in an empty directory. Keep the same terminal open and stop on any error. Install kubectl, Helm 3+, unzip and sha256sum first. You can skip Go, a repository checkout and the Argo CLI.

Start Docker and install Kind. Use Linux AMD64 containers with internet access to GitHub, GHCR, Argo images and OpenTofu providers. This lab needs no AWS account. Reserve a separate kubeconfig so the commands stay off your usual cluster.

### Install Kind if it is not already available

Confirm Docker is running. If Kind is already installed, check its version and proceed. On Linux/WSL amd64, the example below installs 0.30.0; this prepares the workstation before replaying the cluster acceptance steps.

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

```bash
set -e
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```

Stop if `iacstack-manual` already exists or the kubeconfig path is in use.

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

### Create the Kind cluster

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirm `kind-iacstack-manual` and a default StorageClass for two 1 Gi volumes. Stop if the context differs or the class is missing.

## 2. Install Argo and the controller

Argo runs the workflow in `argo-workflows`. Wait for Helm to report `deployed`.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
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
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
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
kubectl iacstack list -n platform-system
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

To decline, stop here and use [the rejection commands]({{< relref "/docs/getting-started/quickstart-review" >}}) instead of the block below.

**Approve only the change you reviewed**, within one hour. The checks below stop if your context, execution or plan changed. If that happens, start the review again.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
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
```

Need help? [Inspect the run and permissions]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

## 7. Optional drift and cleanup {#cleanup}

To try governed destruction before disposing of Kind, use only the **first two command blocks** in the [existing Kubernetes destruction procedure]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#cleanup), after setting `CTX=kind-iacstack-manual` and checking the context. Between those blocks, return to [this lab’s review](#review) and approve the new destroy plan. Then confirm `Destroyed`, `Verified`, and target absence. Do not run the other guide’s namespace or Helm removal. Disposing of Kind alone is not equivalent to governed destroy.

Before deleting, you can try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Delete only this disposable cluster. Its state volume will be lost. Confirm it disappears from the list.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

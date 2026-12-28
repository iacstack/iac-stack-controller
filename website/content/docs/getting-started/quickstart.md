---
title: Argo Quickstart · Kind with PVC
description: Choose the Terraform and NGINX quickstart for replica drift or try the OpenTofu ServiceAccount lab.
weight: 10
---

**[Start with Terraform and NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Serve a page with two replicas, scale to five and approve the drift correction in IaC Stack. Review both plans and inspect the Terraform apply logs for each run.

## ServiceAccount with OpenTofu {#opentofu}

**v0.8.6 · Argo Workflows** Review one OpenTofu change. Approval creates the `hello-stack` ServiceAccount in `iacstack-quickstart`. Verify the message `Hello from Kind` on the account. Use sample data only, as Workflow readers can see the plan.

## 1. Prepare your session

Use Bash on Linux or WSL x86-64 or ARM64 in an empty directory. Keep the same terminal open and stop on any error. Install kubectl, Helm 3+, curl, unzip and sha256sum first. You can skip Go, a repository checkout and the Argo CLI.

Start Docker. Use Linux AMD64 or ARM64 containers with internet access to GitHub, GHCR, Argo images and OpenTofu providers. This lab needs no AWS account. Reserve a separate kubeconfig so the commands stay off your usual cluster.

{{< quickstart-extra "Install Kind if needed" >}}

```sh
set -e
case "$(uname -m)" in
  x86_64) ARCH=amd64; SUM=517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889 ;;
  aarch64|arm64) ARCH=arm64; SUM=7ea2de9d2d190022ed4a8a4e3ac0636c8a455e460b9a13ccf19f15d07f4f00eb ;;
  *) exit 1 ;;
esac
curl -fsSL "https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-$ARCH" -o kind-linux
printf '%s  kind-linux\n' "$SUM" | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
set -e
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```

Stop if `iacstack-manual` already exists or the kubeconfig path is in use.

### Check the CLI

If the v0.8.6 plugin is already on your PATH, run `VERSION=v0.8.6` and skip the installation below.

{{< quickstart-extra "Install the v0.8.6 plugin" >}}

Download both [release files](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.6) and verify the ZIP. Stop if the checksum differs.

On Linux ARM64 download `kubectl-iacstack-v0.8.6-linux-arm64.zip` and replace `linux-amd64` with `linux-arm64` in `ASSET`. Verify the checksum before installation.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.6
for file in kubectl-iacstack-v0.8.6-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.6
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Extract into a new directory and check the version. In a new terminal, export the same PATH again.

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
```

Expect one plugin and `kubectl-iacstack v0.8.6`. Resolve duplicate plugins before continuing.

{{< /quickstart-extra >}}

### Create the Kind cluster

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirm `kind-iacstack-manual` and a default StorageClass for two 1 Gi volumes. Stop if the context differs or the class is missing.

## 2. Install Argo Workflows and the controller

Argo Workflows runs the workflow in `argo-workflows`. Wait for Helm to report `deployed`.

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.6"
test "$(kubectl config current-context)" = kind-iacstack-manual
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

The [controller values](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-values.yaml) watch stacks in `platform-system` and allow native templates in `argo-workflows` with the `iacstack-quickstart` runner account. Restrict template writes to trusted administrators.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
REF=v0.8.6
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Wait for `deployed` before continuing.

## 3. Inspect and register the workflow

Review the [workflow and permissions](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-manual.yaml). This creates the runner account, scoped roles for workflow results, ServiceAccounts and execution claims, the persistent `iacstack-kind-state` volume and the `iacstack-kind-review` WorkflowTemplate. The saved plan uses a separate temporary volume.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Expect the template name and `yes`.

## 4. Submit the stack intent

`workflowRef.name` selects `iacstack-kind-review`. The [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.6/website/static/examples/kind-lab/quickstart-stack.yaml) pins the module revision and sets the message on the ServiceAccount.

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
kubectl iacstack status hello-stack -n platform-system
```

Check for `Pending` before reviewing the plan.

{{< quickstart-extra "Inspect the steps and plan logs" >}}

```bash
kubectl iacstack steps hello-stack -n platform-system
kubectl iacstack logs hello-stack -n platform-system --step plan
```

{{< /quickstart-extra >}}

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

Before deleting, you can try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Delete only this disposable cluster. Its state volume will be lost. Confirm it disappears from the list.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

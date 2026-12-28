---
title: Argo Quickstart · Kind with PVC
description: Choose the Terraform and NGINX quickstart for replica drift or try the OpenTofu ServiceAccount lab.
weight: 10
---

**First result:** one approved ServiceAccount with `Hello from Kind`. [Start here](#opentofu).

**[Optional · Terraform and NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Serve a page with two replicas, scale to five and approve the drift correction in IaC Stack. Review both plans and inspect the Terraform apply logs for each run.

## ServiceAccount with OpenTofu {#opentofu}

**v0.8.5 · Argo Workflows** Review one OpenTofu change. Approval creates the `hello-stack` ServiceAccount in `iacstack-quickstart`. Verify the message `Hello from Kind` on the account. Use sample data only, as Workflow readers can see the plan.

## 1. Prepare the cluster

Start Docker, use Linux/WSL amd64 with Bash, kubectl, Helm 3+, curl, unzip and sha256sum. Use a new directory. Stop if iacstack-manual exists or any command fails.

{{< quickstart-extra "Install Kind if needed" >}}

```sh
set -e
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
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


If the v0.8.5 CLI is already installed, set `VERSION=v0.8.5` and skip the download.

{{< quickstart-extra "Install the v0.8.5 plugin" >}}

Download both [release files](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5) and verify the ZIP. Stop if the checksum differs.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.5
for file in kubectl-iacstack-v0.8.5-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.5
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

Expect one plugin and `kubectl-iacstack v0.8.5`. Resolve duplicate plugins before continuing.

{{< /quickstart-extra >}}

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = kind-iacstack-manual
```

## 2. Install Argo Workflows and the controller

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

```bash
REF=v0.8.5
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

## 3. Inspect and register the workflow

Review the scoped runner, claim permissions, state PVC and `iacstack-kind-review` template. The saved plan has its own volume.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-manual.yaml"
```

## 4. Submit the stack intent

{{< lab-file "kind-lab/quickstart-stack.yaml" >}}

```bash
kubectl create -f "$LAB/quickstart-stack.yaml"
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
```

{{< quickstart-extra "Inspect steps and logs" >}}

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
test "$WORKFLOW_UID:Verified:Confirmed" = "$(kubectl -n platform-system get iacstack hello-stack -o jsonpath='{.status.execution.workflowUID}:{.status.execution.reason}:{.status.execution.closure}')"
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Need help? [Inspect the run and permissions]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

{{< quickstart-extra "Optional · drift and requests" >}}

[Drift]({{< relref "/docs/tutorials/manual-drift" >}}) · [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}})

{{< /quickstart-extra >}}

## 7. Clean up {#cleanup}

Remove only the Kind cluster created here. This also removes the state.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
```

---
title: Argo Quickstart · Kind with PVC
description: Choose the Terraform and NGINX quickstart for replica drift or try the OpenTofu ServiceAccount lab.
weight: 10
---

**[Start with Terraform and NGINX →]({{< relref "/docs/getting-started/quickstart-nginx" >}})** Serve a page with two replicas, scale to five and approve the drift correction in IaC Stack. Review both plans and inspect the Terraform apply logs for each run.

## ServiceAccount with OpenTofu {#opentofu}

**v0.8.5 · Argo Workflows** Review one OpenTofu change. Approval creates the `hello-stack` ServiceAccount in `iacstack-quickstart`. Verify the message `Hello from Kind` on the account. Use sample data only, as Workflow readers can see the plan.

Use Bash on Linux or WSL x86-64 in an empty directory. Keep the same terminal open and stop on any error. Install kubectl, Helm 3+, curl, unzip and sha256sum first. You can skip Go, a repository checkout and the Argo CLI.

## 1. Install the kubectl iacstack plugin {#plugin-download}

{{< plugin-install >}}

Start Docker. Use Linux AMD64 containers with internet access to GitHub, GHCR, Argo images and OpenTofu providers. This lab needs no AWS account. Reserve a separate kubeconfig so the commands stay off your usual cluster.

```bash
set -e
```

{{< quickstart-extra "Install Kind if needed" >}}

```sh
curl -fsSL https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64 -o kind-linux-amd64
printf '%s\n' '517ab7fc89ddeed5fa65abf71530d90648d9638ef0c4cde22c2c11f8097b8889  kind-linux-amd64' | sha256sum -c -
mkdir -p "$HOME/.local/bin"
install -m 0755 kind-linux-amd64 "$HOME/.local/bin/kind"
export PATH="$HOME/.local/bin:$PATH"
kind version
```

{{< /quickstart-extra >}}

```bash
kind get clusters
export KUBECONFIG="$PWD/kind-manual.yaml"
test ! -e "$KUBECONFIG"
```

Stop if `iacstack-manual` already exists or the kubeconfig path is in use.

### Create the Kind cluster

```bash
kind create cluster --name iacstack-manual --kubeconfig "$KUBECONFIG" --wait 2m
kubectl config current-context
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl get storageclass
```

Confirm `kind-iacstack-manual` and a default StorageClass for two 1 Gi volumes. Stop if the context differs or the class is missing.

## 2. Install the workflow engine {#step-2}

{{< engine-tabs "2" "kind" >}}

Argo Workflows runs the workflow in `argo-workflows`. Wait for Helm to report `deployed`.

```bash
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
test "$(kubectl config current-context)" = kind-iacstack-manual
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait --timeout 5m
```

## 3. Install the IaC Stack Controller {#step-3}

{{< engine-tabs "3" "kind" >}}

The [controller values](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-values.yaml) watch stacks in `platform-system` and allow native templates in `argo-workflows` with the `iacstack-quickstart` runner account. Restrict template writes to trusted administrators.

{{< lab-file "kind-lab/quickstart-values.yaml" >}}

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/v0.8.5/website/static/examples/kind-lab
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace \
  -f "$LAB/quickstart-values.yaml" --wait --timeout 5m
```

Wait for `deployed` before continuing.

## 4. Register the workflow {#step-4}

{{< engine-tabs "4" "kind" >}}

Review the [workflow and permissions](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-manual.yaml). This creates the runner account, scoped roles for workflow results, ServiceAccounts and execution claims, the persistent `iacstack-kind-state` volume and the `iacstack-kind-review` WorkflowTemplate. The saved plan uses a separate temporary volume.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Expect the template name and `yes`.

## 5. Submit the stack intent {#step-5}

{{< engine-tabs "5" "kind" >}}

`workflowRef.name` selects `iacstack-kind-review`. The [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/kind-lab/quickstart-stack.yaml) pins the module revision and sets the message on the ServiceAccount.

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

## 6. Review and approve the plan {#review}

{{< engine-tabs "6" "kind" >}}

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

## 7. Verify the resource {#verified}

{{< engine-tabs "7" "kind" >}}

Expect `Verified` and `Hello from Kind false`. Inspect the plan and steps if these values differ. Keep logs private.

```bash
kubectl -n platform-system wait iacstack/hello-stack --for=jsonpath='{.status.execution.finishedAt}' --timeout=5m
kubectl iacstack status hello-stack -n platform-system
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o jsonpath='{.metadata.annotations.message}{" "}{.automountServiceAccountToken}{"\n"}'
```

Need help? [Inspect the run and permissions]({{< relref "/docs/getting-started/quickstart-review" >}}#diagnostics).

## 8. Optional drift and cleanup {#cleanup}

{{< engine-tabs "8" "kind" >}}

Before deleting, you can try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}). Delete only this disposable cluster. Its state volume will be lost. Confirm it disappears from the list.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kind delete cluster --name iacstack-manual --kubeconfig "$KUBECONFIG"
kind get clusters
```

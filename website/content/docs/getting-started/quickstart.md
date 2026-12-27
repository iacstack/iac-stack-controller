---
title: Quickstart · Terraform and NGINX on Kind
description: Approve an Argo Workflows plan and correct replica drift from five back to two.
weight: 10
---

Use IaC Stack v0.8.0 to serve a page with NGINX and correct a manual change. Terraform creates a two-replica Deployment, a Service and a ConfigMap. Argo waits for approval on both plans.

For tutorials using `hello-stack`, follow the [OpenTofu ServiceAccount lab](#opentofu). Use a separate disposable cluster for each lab.

## 1. Install the plugin

Start Bash in an empty folder on Linux x86-64 or Git Bash on Windows x64. Use local Docker with Linux containers, Kind, kubectl, Helm 3, curl, unzip and sha256sum. Only use sample data. Workflow readers can see the plan. Stop on any error.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
URL=https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION
case "$(uname -s)" in
  Linux) OS=linux ; EXT= ;;
  MINGW*|MSYS*) OS=windows ; EXT=.exe ;;
  *) exit 1 ;;
esac
ZIP=kubectl-iacstack-$VERSION-$OS-amd64.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
grep -Fx "$(sha256sum "$ZIP")" sums
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
kubectl iacstack version
```

## 2. Create the cluster and install the components

Check that the name is available and the cluster has a default StorageClass. Keep this terminal open. The examples come from the documentation site and use published v0.8.0 images.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
test ! -e "$KUBECONFIG"
if kind get clusters | grep -Fxq "$CLUSTER"; then exit 1; fi
kind create cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --wait 2m
test "$(kubectl config current-context)" = "kind-$CLUSTER"
kubectl get storageclass

LAB=https://iacstack.io/examples/terraform-nginx
for f in main.tf values.yaml workflow.yaml stack.yaml; do
  curl -fsSL "$LAB/$f" -o "$f"
done
helm install argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm --version 2.0.20 -n argo-workflows --create-namespace --wait
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0 -n platform-system --create-namespace -f values.yaml --wait
```

## 3. Review the module and register the workflow

The generator produces an offline reference. Apply the NGINX bundle after reviewing its permissions, volumes and images. The immutable `nginx-module` ConfigMap holds the runner’s copy of `main.tf`. The template checks its SHA-256 against the stack revision before planning and applying. Editing only the local copy has no effect.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo --backend pvc --preset manual-approval --output exemplo
kubectl iacstack contract validate exemplo/workflow.yaml
cat main.tf
cat workflow.yaml
sed -n '/^apiVersion: argoproj.io/,$p' workflow.yaml > review.yaml
kubectl iacstack contract validate review.yaml
kubectl apply -f workflow.yaml
cat stack.yaml
kubectl create -f stack.yaml
kubectl iacstack list -n platform-system
kubectl iacstack status web-stack -n platform-system
```

## 4. Review the plan and approve it by ID

Wait for `APPROVAL Pending`. Capture the execution identity before review. The ID belongs to a single plan. In Git Bash write only the ID and a single LF line ending.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
BINDING=$(current_plan)
PLAN_ID=${BINDING#*:}
test -n "${BINDING%:*}"
test -n "$PLAN_ID"
printf '%s\n' "$PLAN_ID" > plan.id
kubectl iacstack plan web-stack -n platform-system
```

For creation, expect three additions, no changes and no deletions. Verify the namespace, image and two replicas. On the second approval, only accept the replica correction from step 6. Stop and review again if anything differs.

```bash
read -r PLAN_ID < plan.id && echo "$PLAN_ID"
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  test "$BINDING" = "$(current_plan)" &&
  test "$PLAN_ID" = "${BINDING#*:}" &&
  kubectl iacstack approve web-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Follow the apply and open NGINX

Approval releases the saved plan for apply. Wait for the `apply` step to finish before reading the logs. Check for `Succeeded`, `Verified` and two available replicas.

```bash
kubectl iacstack steps web-stack -n platform-system
kubectl iacstack logs web-stack -n platform-system --step apply
kubectl iacstack status web-stack -n platform-system
kubectl get deployments,pods,services -n iacstack-quickstart
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

Open [the local page](http://127.0.0.1:18082). Look for “Managed by Terraform” and stop forwarding with Ctrl+C.

## 6. Cause drift and approve the repair

The two-minute interval starts when the previous execution finishes. Wait for a new run showing `TRIGGER DriftCheck` and `NoChanges`. Scale outside Terraform.

```bash
kubectl iacstack status web-stack -n platform-system
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl get deployments,pods,services -n iacstack-quickstart
```

Check for five pods. Wait for `Pending` on the next `DriftCheck`. Repeat **all of step 4** to collect a fresh ID. The plan should only update the Deployment from five to two replicas without creating or destroying resources. After approval repeat step 5. Verify one applied change and two available replicas.

## 7. Remove the test cluster

Deletion removes the lab state volumes.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  kind delete cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG"
```

---

## Separate lab · ServiceAccount with OpenTofu {#opentofu}

**v0.8.0 · Argo Workflows** Review one OpenTofu change. Approval creates the `hello-stack` ServiceAccount in `iacstack-quickstart`. Verify the message `Hello from Kind` on the account. Use sample data only, as Workflow readers can see the plan.

## 1. Prepare your session

Use Bash on Linux or WSL x86-64 in an empty directory. Keep the same terminal open and stop on any error. Install kubectl, Helm 3+, curl, unzip and sha256sum first. You can skip Go, a repository checkout and the Argo CLI.

Start Docker. Use Linux AMD64 containers with internet access to GitHub, GHCR, Argo images and OpenTofu providers. This lab needs no AWS account. Reserve a separate kubeconfig so the commands stay off your usual cluster.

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

Stop if `iacstack-manual` already exists or the kubeconfig path is in use.

### Check the CLI

If the v0.8.0 plugin is already on your PATH, run `VERSION=v0.8.0` and skip the installation below.

{{< quickstart-extra "Install the v0.8.0 plugin" >}}

Download both [release files](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) and verify the ZIP. Stop if the checksum differs.

```sh
set -eo pipefail
umask 077
RELEASE=https://github.com/iacstack/iac-stack-controller/releases/download/v0.8.0
for file in kubectl-iacstack-v0.8.0-linux-amd64.zip kubectl-iacstack-SHA256SUMS; do
  curl -fsSL "$RELEASE/$file" -o "$file"
done
```

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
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

Expect one plugin and `kubectl-iacstack v0.8.0`. Resolve duplicate plugins before continuing.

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
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.0"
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

Review the [workflow and permissions](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-manual.yaml). This creates the runner account, scoped roles for workflow results, ServiceAccounts and execution claims, the persistent `iacstack-kind-state` volume and the `iacstack-kind-review` WorkflowTemplate. The saved plan uses a separate temporary volume.

{{< lab-file "kind-lab/quickstart-manual.yaml" >}}

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual
kubectl apply -f "$LAB/quickstart-manual.yaml"
kubectl -n argo-workflows get workflowtemplate iacstack-kind-review
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
```

Expect the template name and `yes`.

## 4. Submit the stack intent

`workflowRef.name` selects `iacstack-kind-review`. The [stack](https://github.com/iacstack/iac-stack-controller/blob/v0.8.0/website/static/examples/kind-lab/quickstart-stack.yaml) pins the module revision and sets the message on the ServiceAccount.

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

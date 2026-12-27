---
title: Quickstart · Terraform and NGINX on Kind
description: Approve an Argo Workflows plan and correct replica drift from five back to two.
weight: 11
---

Use IaC Stack v0.8.0 to serve a page with NGINX and correct a manual change. Terraform creates a two-replica Deployment, a Service and a ConfigMap. Argo waits for approval on both plans.

For tutorials using `hello-stack`, follow the [OpenTofu ServiceAccount lab]({{< relref "/docs/getting-started/quickstart" >}}#opentofu). Use a separate disposable cluster for each lab.

## 1. Install the plugin

Start Bash in an empty folder on Linux x86-64 or Git Bash on Windows x64. Use local Docker with Linux containers, Kind, kubectl, Helm 3, curl, unzip and sha256sum. Only use sample data. Workflow readers can see the plan. Stop on any error.

Set the release and download location. Bash stops on errors.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.0
URL=https://github.com/iacstack/iac-stack-controller/releases/download/$VERSION
```

Select the Linux or Windows Git Bash package.

```bash
case "$(uname -s)" in
  Linux) OS=linux ; EXT= ;;
  MINGW*|MSYS*) OS=windows ; EXT=.exe ;;
  *) exit 1 ;;
esac
```

Download the ZIP and checksums from the same release.

```bash
ZIP=kubectl-iacstack-$VERSION-$OS-amd64.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
```

Verify the ZIP. Continue only if the matching checksum is printed.

```bash
grep -Fx "$(sha256sum "$ZIP")" sums
```

Extract the plugin and put its folder on the session PATH.

```bash
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
```

Check that kubectl finds v0.8.0.

```bash
kubectl iacstack version
```

## 2. Create the cluster and install the components

Check that the name is available and the cluster has a default StorageClass. Keep this terminal open. The examples come from the documentation site and use published v0.8.0 images.

Use an isolated kubeconfig and check existing cluster names.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
```

Stop if either the file or cluster already exists.

```bash
test ! -e "$KUBECONFIG"
if kind get clusters | grep -Fxq "$CLUSTER"; then exit 1; fi
```

Create the Kind cluster and wait for its node to become ready.

```bash
kind create cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG" --wait 2m
```

Check the context and find the default StorageClass. It provisions state and plan volumes.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER"
kubectl get storageclass
```

### Lab files

Download the Terraform module, Helm values, workflow and stack declaration.

```bash
LAB=https://iacstack.io/examples/terraform-nginx
for f in main.tf values.yaml workflow.yaml stack.yaml; do
  curl -fsSL "$LAB/$f" -o "$f"
done
```

### Install Argo Workflows

Helm creates the `argo-workflows` namespace and installs the workflow engine. Wait for `STATUS: deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  -n argo-workflows --create-namespace --wait
```

### Install the IaC Stack Controller

The controller watches stacks in `platform-system`. The `values.yaml` file specifies the Argo account allowed to run the template. Wait for `STATUS: deployed`.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.0 \
  -n platform-system --create-namespace \
  -f values.yaml --wait
```

## 3. Review the module and register the workflow

The generator produces an offline reference. Apply the NGINX bundle after reviewing its permissions, volumes and images. The immutable `nginx-module` ConfigMap holds the runner’s copy of `main.tf`. The template checks its SHA-256 against the stack revision before planning and applying. Editing only the local copy has no effect.

Generate a local Terraform example with PVC storage and manual approval.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo \
  --backend pvc --preset manual-approval --output exemplo
```

Check the example contract offline.

```bash
kubectl iacstack contract validate exemplo/workflow.yaml
```

Find `replicas = 2` in the Deployment and identify the other two resources.

```bash
cat main.tf
```

Inspect the bundle you will register, including runner permissions.

```bash
cat workflow.yaml
```

Extract the WorkflowTemplate for offline validation. Look for `StaticProfileValid`.

```bash
sed -n '/^apiVersion: argoproj.io/,$p' workflow.yaml > review.yaml
kubectl iacstack contract validate review.yaml
```

Register `nginx-review` and its supporting resources.

```bash
kubectl apply -f workflow.yaml
```

### Create the stack

Check the selected module, workflow and `driftCheckInterval: 2m`.

```bash
cat stack.yaml
```

Create `web-stack` to start the first plan.

```bash
kubectl create -f stack.yaml
```

List stacks and inspect `web-stack`. Repeat the status command until `Pending` appears.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status web-stack -n platform-system
```

## 4. Review the plan and approve it by ID

Wait for `APPROVAL Pending`. Capture the execution identity before review. The ID belongs to a single plan. In Git Bash write only the ID and a single LF line ending.

Define a function that reads the workflow UID and plan ID together.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system \
    -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
```

Save the identifiers of the execution you will review.

```bash
BINDING=$(current_plan)
PLAN_ID=${BINDING#*:}
test -n "${BINDING%:*}"
test -n "$PLAN_ID"
```

Save the ID in `plan.id` to display it before approval.

```bash
printf '%s\n' "$PLAN_ID" > plan.id
```

### Review the plan

Read the changes proposed by Terraform.

```bash
kubectl iacstack plan web-stack -n platform-system
```

For creation, expect three additions, no changes and no deletions. Verify the namespace, image and two replicas. On the second approval, only accept the replica correction from step 6. Stop and review again if anything differs.

Check the ID you will pass to the CLI.

```bash
read -r PLAN_ID < plan.id && echo "$PLAN_ID"
```

### Manual approval

Recheck the context and both identifiers. If they still match, the CLI approves the reviewed plan.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  test "$BINDING" = "$(current_plan)" &&
  test "$PLAN_ID" = "${BINDING#*:}" &&
  kubectl iacstack approve web-stack -n platform-system --plan-id "$PLAN_ID"
```

## 5. Follow the apply and open NGINX

Approval releases the saved plan for apply. Wait for the `apply` step to finish before reading the logs. Check for `Succeeded`, `Verified` and two available replicas.

Track the steps until `apply` shows `Succeeded`.

```bash
kubectl iacstack steps web-stack -n platform-system
```

Find `Apply complete!` in the Terraform logs.

```bash
kubectl iacstack logs web-stack -n platform-system --step apply
```

Confirm the stack is `ready` with reason `Verified`.

```bash
kubectl iacstack status web-stack -n platform-system
```

Check both replicas and the `iacstack-demo` Service.

```bash
kubectl get deployments,pods,services -n iacstack-quickstart
```

### Open the page

Forward Service port 80 to local port 18082 on the loopback interface only.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

Open [the local page](http://127.0.0.1:18082). Look for “Managed by Terraform” and stop forwarding with Ctrl+C.

## 6. Cause drift and approve the repair

The two-minute interval starts when the previous execution finishes. Wait for a new run showing `TRIGGER DriftCheck` and `NoChanges`. Scale outside Terraform.

Check the trigger and result of the scheduled run.

```bash
kubectl iacstack status web-stack -n platform-system
```

Scale only the Kubernetes Deployment. The Terraform module still declares two replicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
```

Check how many replicas became available.

```bash
kubectl get deployments,pods,services -n iacstack-quickstart
```

Check for five pods. Wait for `Pending` on the next `DriftCheck`. Repeat **all of step 4** to collect a fresh ID. The plan should only update the Deployment from five to two replicas without creating or destroying resources. After approval repeat step 5. Verify one applied change and two available replicas.

## 7. Remove the test cluster

Deletion removes the lab state volumes.

Check the context before removing this Kind lab cluster.

```bash
test "$(kubectl config current-context)" = "kind-$CLUSTER" &&
  kind delete cluster --name "$CLUSTER" --kubeconfig "$KUBECONFIG"
```

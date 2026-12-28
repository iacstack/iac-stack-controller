---
title: Quickstart · Terraform and NGINX on Kind
description: Approve an Argo Workflows plan and correct replica drift from five back to two.
weight: 11
---

Use IaC Stack v0.8.6 to serve a page with NGINX and correct a manual change. Terraform creates a two-replica Deployment, a Service and a ConfigMap. Argo waits for approval on both plans.

For tutorials using `hello-stack`, follow the [OpenTofu ServiceAccount lab]({{< relref "/docs/getting-started/quickstart" >}}#opentofu). Use a separate disposable cluster for each lab.

## 1. Install the plugin

Start Bash in an empty folder on Linux x86-64 or Git Bash on Windows x64. Use local Docker with Linux containers, Kind, kubectl, Helm 3, curl, unzip and sha256sum. Only use sample data. Workflow readers can see the plan. Stop on any error.

Set the release and download location. Bash stops on errors.

```bash
set -eo pipefail
umask 077
VERSION=v0.8.6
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
case "$(uname -m)" in
  x86_64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) exit 1 ;;
esac
ZIP=kubectl-iacstack-$VERSION-$OS-$ARCH.zip
curl -fsSL "$URL/$ZIP" -o "$ZIP"
curl -fsSL "$URL/kubectl-iacstack-SHA256SUMS" -o sums
```

Verify the ZIP. Continue only if the ZIP is marked `OK`.

```bash
sha256sum --check --ignore-missing sums
```

Extract the plugin and put its folder on the session PATH.

```bash
mkdir bin
unzip -q "$ZIP" -d bin
chmod +x "bin/kubectl-iacstack$EXT"
export PATH="$PWD/bin:$PATH"
```

Check that kubectl finds v0.8.6.

```bash
kubectl iacstack version
```

## 2. Create the cluster and install the components

Check that the name is available and the cluster has a default StorageClass. Keep this terminal open. The examples and images use the same v0.8.6 release.

Use an isolated kubeconfig and check existing cluster names.

```bash
export KUBECONFIG=kind.yaml
CLUSTER=iacstack-nginx
kind get clusters
```

Stop if either the file or cluster already exists.

```bash
test ! -e "$KUBECONFIG"
CLUSTERS=$(kind get clusters)
for name in $CLUSTERS; do
  if [[ "$name" == "$CLUSTER" ]]; then exit 1; fi
done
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

Download the Terraform module, HTML page, Helm values, supporting resources, template and stack. Keep the files together and preserve LF line endings.

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/$VERSION/website/static/examples/terraform-nginx
for f in main.tf index.html values.yaml resources.yaml workflow.yaml stack.yaml; do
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
  --version 0.8.6 \
  -n platform-system --create-namespace \
  -f values.yaml --wait
```

## 3. Review the module and register the workflow

Read the module that will run. Find `replicas = 2` in the Deployment, the Service and the ConfigMap that reads `index.html`.

```bash
cat main.tf
```

Check the page that NGINX will serve.

```bash
cat index.html
```

### Generate a reference workflow (optional)

Generate a generic example for comparison. The next section uses the NGINX template downloaded in step 2.

```bash
kubectl iacstack generate workflow --tool terraform --engine argo \
  --backend pvc --preset manual-approval --output exemplo
```

Validate the generated example offline.

```bash
kubectl iacstack contract validate exemplo/workflow.yaml
```

### Register the NGINX workflow

Review the runner permissions, namespace and persistent volume claim.

```bash
cat resources.yaml
```

Review the plan, approval and apply steps in the template.

```bash
cat workflow.yaml
```

Validate the exact template you will apply. Look for `StaticProfileValid`.

```bash
kubectl iacstack contract validate workflow.yaml
```

Create the supporting resources for the runner and Terraform state.

```bash
kubectl apply -f resources.yaml
```

Load both local files into the module ConfigMap in the Argo namespace.

```bash
kubectl create configmap nginx-module -n argo-workflows --from-file=main.tf --from-file=index.html
```

Make that copy immutable so the files stay the same between plan and apply.

```bash
kubectl patch configmap nginx-module -n argo-workflows --type merge -p '{"immutable":true}'
```

Register `nginx-review`. It checks the digest of both files before planning and applying. Use the supplied files unchanged.

```bash
kubectl apply -f workflow.yaml
```

### Create the stack

Check `sourceRef`, `workflowRef` and `driftCheckInterval: 2m`. Omit `sourceRef.version`. The controller defaults to `latest` internally. This source is a local ConfigMap, so no Git branch is fetched.

```bash
cat stack.yaml
```

Create `web-stack` to start planning.

```bash
kubectl create -f stack.yaml
```

List the stacks in the controller namespace.

```bash
kubectl iacstack list -n platform-system
```

Repeat until you see `APPROVAL Pending`.

```bash
kubectl iacstack status web-stack -n platform-system
```

## 4. Review the plan and approve it by ID

Read the workflow UID and pending plan ID together so you can check both after review.

```bash
current_plan() {
  kubectl get iacstack web-stack -n platform-system \
    -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}'
}
```

Save the pair for this review.

```bash
BINDING=$(current_plan)
test -n "${BINDING%:*}"
```

Read the pending ID directly from the stack status.

```bash
PLAN_ID=$(kubectl get iacstack web-stack -n platform-system -o jsonpath='{.status.execution.approval.planID}')
```

Check that the ID is present before reading the plan.

```bash
test -n "$PLAN_ID"
echo "$PLAN_ID"
```

Review the changes in the CLI.

```bash
kubectl iacstack plan web-stack -n platform-system
```

On creation, verify the NGINX image, two replicas and `3 to add, 0 to change, 0 to destroy`. On drift correction, expect only `5` to `2` and `0 to add, 1 to change, 0 to destroy`. Stop if anything differs.

Approve only if the context, workflow and plan still match. If a check fails, restart step 4.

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

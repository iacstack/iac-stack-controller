---
title: Quickstart · Kind
linkTitle: Kind
description: Use OpenTofu to create the hello-stack ServiceAccount and approve the plan in your terminal.
weight: 10
---

You’ll create a disposable local cluster. Use Docker with Linux containers, Kind 0.30.0 and an empty directory. The name `iacstack-manual` must be available.

## 1. Install the plugin {#plugin-download}

[Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) to follow the run, review the plan and approve the change.

With `kubectl`, Helm 3+ and curl available, open Bash in that directory. Use a new session to isolate the lab’s `KUBECONFIG`.

```bash
export KUBECONFIG="$PWD/kind-iacstack.yaml"
kind create cluster --name iacstack-manual --wait 2m
```

## 2. Install the workflow engine {#step-2}

Select an engine to update the remaining steps. If it’s already installed, skip to step 3.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

Argo uses the default StorageClass. Use sample data because anyone who can read the Workflow can see the plan.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo-workflows --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

For this preview, ask your platform team for the [kit and runner image]({{< relref "/docs/getting-started/adoption-kit" >}}) and a private POSIX StorageClass.

Use the `CustomRun` approval gate and restrict access to review Secrets. Wait for the controller and webhook to become available.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.18.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
```

{{< engine-part "end" >}}

## 3. Install IaC Stack Controller {#step-3}

Helm reads the configuration from the repository. Skip the install if the controller already watches `platform-system` with this engine.

{{< engine-part "argo" >}}

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Create only the namespaces that are missing.

```bash
kubectl create namespace iacstack-quickstart
kubectl create namespace tekton-pvc
```

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-values.yaml
```

{{< engine-part "end" >}}

Check that all three resource types are registered.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

## 4. Register the workflow {#step-4}

{{< engine-part "argo" >}}

The file creates the `iacstack-quickstart` runner ServiceAccount, permissions, volume and WorkflowTemplate. No additional Helm service account is needed.

{{< lab-file "kind-lab/quickstart-manual.yaml" "workflow.yaml" "View the Argo WorkflowTemplate and permissions" >}}

```bash
kubectl create -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-manual.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/tekton-pvc-access.yaml" "access.yaml" "View account, permissions and storage" >}}

{{< lab-file "adoption/tekton-pvc.yaml" "workflow.yaml" "View the Tekton Pipeline" >}}

```bash
curl -fsSL -o access.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc-access.yaml
curl -fsSL -o workflow.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/tekton-pvc.yaml
```

Edit both files. Replace every occurrence of each placeholder.

- In `access.yaml`, replace `STORAGE_CLASS` with the StorageClass name.
- In `workflow.yaml`, replace `KIT_HTTPS_URL` with the kit URL, `KIT_COMMIT` with its approved full SHA and `RUNNER_IMAGE_DIGEST` with the full image reference including its digest.

Validate the contract and test the workflow locally. If both commands pass, create the access resources.

```bash
kubectl iacstack contract validate workflow.yaml
kubectl iacstack contract test workflow.yaml
```

```bash
kubectl create -f access.yaml
kubectl create -f workflow.yaml
```

{{< engine-part "end" >}}

## 5. Submit the intent {#step-5}

The intent selects the workflow in `workflowRef` and the OpenTofu source in `sourceRef`. It requests the `hello-stack` account in the `iacstack-quickstart` namespace.

{{< engine-part "argo" >}}

{{< lab-file "kind-lab/quickstart-stack.yaml" "stack.yaml" "View the intent" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/kind-lab/quickstart-stack.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

{{< lab-file "adoption/pvc-intent.yaml" "stack.yaml" "View the intent" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/pvc-intent.yaml
```

In `stack.yaml`, replace `MODULE_COMMIT` with the approved commit for `hello` in the repository registered as `quickstart`. This differs from the kit commit.

{{< engine-part "end" >}}

```bash
kubectl create -f stack.yaml
```

## 6. Review and approve the plan {#review}

Wait for the approval request. The first command prints the run UID and plan ID. The second shows the proposed changes.

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan hello-stack -n platform-system
```

{{< engine-part "argo" >}}

For creation, expect `1 to add, 0 to change, 0 to destroy`. Check for `hello-stack`, `Hello from Kind` and `automount_service_account_token = false`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

For creation, expect `operation` to be `apply` and only `create: 1` in `actions`. Verify the `module` and `scripts` commits. The review summarizes actions, so check the target and inputs in `stack.yaml`.

{{< engine-part "end" >}}

### Approve the reviewed plan {#decision}

Replace `PLAN_ID` with the ID you just reviewed. Approve within one hour. If any command fails, the run changes or the plan differs, stop and review again.

```bash
kubectl iacstack approve hello-stack -n platform-system --plan-id PLAN_ID
```

## 7. Verify the result {#verified}

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
```

Check for `Verified` and `Confirmed` on the same `WORKFLOW_UID`. If the outcome is uncertain, preserve the state and do not repeat the apply.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o yaml
```

Check that `metadata.annotations.message` matches `stack.yaml` and that `automountServiceAccountToken` is `false`.

If you chose Argo, try [correcting drift]({{< relref "/docs/tutorials/manual-drift" >}}) before cleanup or use another cluster to [deploy NGINX with Terraform]({{< relref "/docs/getting-started/quickstart-nginx" >}}).

## 8. Clean up the lab {#cleanup}

The disposable cluster holds all the local resources for this exercise. Check the context. If it is `kind-iacstack-manual` and you have saved what you need, remove only this cluster and close this session.

```bash
kubectl config current-context
```

```bash
kind delete cluster --name iacstack-manual
```

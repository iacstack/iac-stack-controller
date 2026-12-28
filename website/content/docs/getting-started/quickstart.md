---
title: Quickstart Kind
linkTitle: Kind
description: Deploy NGINX with Terraform and Argo Workflows, review the plan and correct drift.
weight: 10
aliases:
  - /docs/getting-started/quickstart-nginx/
---

Choose **Argo Workflows** to deploy NGINX with Terraform and correct drift from five replicas to two. **Tekton Pipelines** uses the OpenTofu adoption kit to create a ServiceAccount. Use a disposable cluster and test data.

## 1. Create the cluster {#plugin-download}

[Install the v0.8.5 plugin]({{< relref "/docs/getting-started/install-cli" >}}) if needed. Use Bash with Docker, Kind, curl, kubectl and Helm 3+. Stay in the same terminal and stop if a command fails.

```bash
kind create cluster --name iacstack-quickstart --wait 2m
kubectl config current-context
kubectl get storageclass
```

Check for the `kind-iacstack-quickstart` context and a StorageClass marked `(default)`.

## 2. Install the workflow engine {#step-2}

Select an engine to update the remaining steps. If it’s already installed, skip to step 3.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

The lab runner can read stacks and create claims in every namespace. Workflow readers can see the plan. Use trusted modules only.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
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

{{< engine-part "argo" >}}

The Helm flag `-n iacstack-system` selects where to install the controller. You can choose another namespace at installation. In v0.8.5, `-f` configures the `terraform-manual` alias to use the template and the `iacstack-runner` account in `argo`. Stacks from any namespace can use this alias. Wait for `STATUS: deployed`.

{{< lab-file "terraform-nginx/values.yaml" >}}

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Helm reads the configuration from the repository. Skip the install if the controller already watches `platform-system` with this engine.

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

Check that all three resource types are registered.

```bash
kubectl get crd iacstacks.iacstack.io iacstackapprovals.iacstack.io iacstackclaims.iacstack.io
```

{{< engine-part "end" >}}

## 4. Register the workflow {#step-4}

{{< engine-part "argo" >}}

- `resources.yaml` creates the runner ServiceAccount, RBAC, target namespace and state PVC. Permissions to modify Deployments, Services and ConfigMaps stay in `iacstack-quickstart`.
- `workflow.yaml` defines the Terraform plan, manual approval and application of the saved plan.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/workflow.yaml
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

{{< engine-part "argo" >}}

The `web-stack` intent points to the [Terraform module in Git](https://github.com/iacstack/iac-stack-controller/tree/8380191a5bb7c07b533e95c80290d6ada16b2e3f/examples/terraform-nginx). The directory contains `main.tf` and `index.html`. The runner fetches the commit in `sourceRef.version` and keeps the same checkout through apply. The stack checks for drift every two minutes.

{{< lab-file "terraform-nginx/stack.yaml" >}}

Choose the IaCStack namespace with `STACK_NS`. Use `iacstack-quickstart`, created in step 4, or select another existing namespace such as `dev`. Keep the variable in the same terminal to review and approve the plan. The Terraform module always deploys NGINX in `iacstack-quickstart`.

```bash
STACK_NS=iacstack-quickstart
kubectl create -n "$STACK_NS" -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/stack.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

The intent selects the workflow in `workflowRef` and the OpenTofu source in `sourceRef`. It requests the `hello-stack` account in the `iacstack-quickstart` namespace.

{{< lab-file "adoption/pvc-intent.yaml" "stack.yaml" "View the intent" >}}

```bash
curl -fsSL -o stack.yaml https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/adoption/pvc-intent.yaml
```

In `stack.yaml`, replace `MODULE_COMMIT` with the approved commit for `hello` in the repository registered as `quickstart`. This differs from the kit commit.

```bash
kubectl create -f stack.yaml
```

{{< engine-part "end" >}}

## 6. Review and approve the plan {#review}

{{< engine-part "argo" >}}

Keep the workflow UID and plan ID printed before the review.

```bash
kubectl wait -n "$STACK_NS" iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n "$STACK_NS"
```

For creation, check for `nginx:1.28-alpine`, two replicas and `3 to add, 0 to change, 0 to destroy`. Terraform creates a Deployment, a Service and the `iacstack-page` ConfigMap that supplies HTML to NGINX in `iacstack-quickstart`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Wait for the approval request. The first command prints the run UID and plan ID. The second shows the proposed changes.

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}'
kubectl iacstack plan hello-stack -n platform-system
```

For creation, expect `operation` to be `apply` and only `create: 1` in `actions`. Verify the `module` and `scripts` commits. The review summarizes actions, so check the target and inputs in `stack.yaml`.

{{< engine-part "end" >}}

### Approve the reviewed plan {#decision}

{{< engine-part "argo" >}}

Replace `PLAN_ID` with the reviewed ID. If the plan differs, [reject it or troubleshoot]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n "$STACK_NS" --plan-id PLAN_ID
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Replace `PLAN_ID` with the ID you just reviewed. Approve within one hour. If any command fails, the run changes or the plan differs, stop and review again.

```bash
kubectl iacstack approve hello-stack -n platform-system --plan-id PLAN_ID
```

{{< engine-part "end" >}}

## 7. Verify the result {#verified}

{{< engine-part "argo" >}}

```bash
kubectl wait -n "$STACK_NS" iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status web-stack -n "$STACK_NS"
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Check the same UID, `Verified`, `InSync` and `2/2`. Open [the local page](http://127.0.0.1:18082) while the command below runs. Look for “Managed by Terraform” and stop forwarding with Ctrl+C.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

**Trigger and correct drift**

Scale the Deployment directly. Terraform still declares two replicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Check for `5/5`. [Repeat step 6](#review) to wait for the next `DriftCheck`. The interval starts when the previous execution ends. Approve with the **new ID** only if the plan reduces replicas from five to two with `0 to add, 1 to change, 0 to destroy`. [Repeat the checks](#verified) and confirm `2/2`.

**Try another module**

Download `stack.yaml` in step 5. Give the stack a new name and choose an existing namespace. Set `sourceRef` to a trusted public HTTPS repository, the module directory and a full commit SHA. Keep `terraform-manual` and the local backend. The runner needs access to Git and the provider registry. Each stack has its own state. Use unique resource names and adjust RBAC if your module needs other permissions.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status hello-stack -n platform-system
```

Check for `Verified` and `Confirmed` on the same `WORKFLOW_UID`. If the outcome is uncertain, preserve the state and do not repeat the apply.

```bash
kubectl -n iacstack-quickstart get serviceaccount hello-stack -o yaml
```

Check that `metadata.annotations.message` matches `stack.yaml` and that `automountServiceAccountToken` is `false`.

{{< engine-part "end" >}}

## 8. Clean up the lab {#cleanup}

This deletes the test cluster and all its state volumes.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

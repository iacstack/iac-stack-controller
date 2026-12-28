---
title: Quickstart Kind
linkTitle: Kind
description: Review and approve a plan on Kubernetes. Deploy NGINX with Argo and Terraform or create a ServiceAccount with Tekton and OpenTofu.
weight: 10
aliases:
  - /docs/getting-started/quickstart-kubernetes/
  - /docs/getting-started/quickstart-nginx/
---

In this lab, you install the IaC Stack Controller, declare what you want to create in an `IaCStack` and review the plan in your terminal. Once you approve it, the workflow applies the plan and you verify the result in Kubernetes.

Choose one path in step 2.

- **Argo Workflows + Terraform** — deploy NGINX, open the page and scale from two replicas to five. Then review and approve the drift correction back to two.
- **Tekton Pipelines + OpenTofu** — create a ServiceAccount and check its message. Prepare the [Git kit and runner image]({{< relref "/docs/getting-started/adoption-kit" >}}) before starting this path.

## 1. Prepare the cluster {#plugin-download}

[Install the v0.8.5 plugin]({{< relref "/docs/getting-started/install-cli" >}}) if needed. Use Bash with curl, kubectl and Helm 3+. Stay in the same terminal and stop if a command fails.

**Already have a Kubernetes test cluster?** Skip Kind creation and check the context and StorageClass below. Use an isolated cluster with dynamic volume provisioning, repository access and permission to install CRDs and RBAC. The Argo example uses the `argo` namespace.

For a local cluster, use Docker and the [latest stable Kind release](https://github.com/kubernetes-sigs/kind/releases/latest). Without `--image`, Kind uses the default image for your installed version. We tested **Kind v0.33.0 with Kubernetes v1.37.0**. The Tekton release in this guide requires Kubernetes 1.28 or later.

```bash
kind create cluster --name iacstack-quickstart --wait 2m
```

In either case, check the cluster before installing components.

```bash
kubectl config current-context
kubectl get storageclass
```

Confirm the test cluster context (`kind-iacstack-quickstart` on Kind) and a StorageClass marked `(default)`.

## 2. Install the workflow engine {#step-2}

Select an engine to update the remaining steps. If already installed, check that it manages the lab namespaces and skip to step 3.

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

Work in an empty directory. Confirm with your platform team that the runner can fetch both the [kit and module]({{< relref "/docs/getting-started/adoption-kit" >}}) commits over HTTPS. On Kind, use the `standard` StorageClass.

Tekton uses a `CustomRun` to wait for your decision. Restrict access to review Secrets.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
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

- In `access.yaml`, replace `STORAGE_CLASS` with `standard`. For a different POSIX StorageClass, also update `storageClass` in `workflow.yaml` and in the approved kit scope.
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

The `web-stack` intent points to the [Terraform module in Git](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-nginx). The directory contains `main.tf` and `index.html`. With `sourceRef.version` omitted, the runner resolves the `main` branch at the first plan. The preview manifest pins a test commit. Apply uses the same checkout as the approved plan. The stack checks for drift every two minutes.

{{< lab-file "terraform-nginx/stack.yaml" >}}

Create the `web-stack` IaCStack in the `iacstack-quickstart` namespace created in step 4.

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/{{% quickstart-ref "kind-stack" %}}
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
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

For creation, check for `nginx:1.28-alpine`, two replicas and `3 to add, 0 to change, 0 to destroy`. Terraform creates a Deployment, a Service and the `iacstack-page` ConfigMap that supplies HTML to NGINX in `iacstack-quickstart`.

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

Wait for the approval request. The first command prints the run UID and plan ID. The second shows the proposed changes.

```bash
kubectl wait -f stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan hello-stack -n platform-system
```

For creation, expect `operation` to be `apply` and only `create: 1` in `actions`. Verify the `module` and `scripts` commits. The review summarizes actions, so check the target and inputs in `stack.yaml`.

{{< engine-part "end" >}}

### Approve the reviewed plan {#decision}

{{< engine-part "argo" >}}

Replace `PLAN_ID` with the reviewed ID. If the plan differs, [reject it or troubleshoot]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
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
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status web-stack -n iacstack-quickstart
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

Want to try another resource on the same cluster? Create a new intent that points to a different Terraform module.

{{< kind-example "Example: create a service with HashiCorp HTTP Echo" >}}

Compare this intent with step 5. Set `metadata.name` to `echo-stack` and `spec.sourceRef.path` to `examples/terraform-http-echo`. Keep the same `terraform-manual` workflow and permissions.

The [lab module](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-http-echo) creates a Deployment and a Service for [HashiCorp HTTP Echo](https://github.com/hashicorp/http-echo). It runs on Kind without AWS and leaves NGINX running. The intent below already includes these changes.

{{< lab-file "terraform-http-echo/stack.yaml" "open" >}}

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-http-echo/{{% quickstart-ref "kind-stack" %}}
kubectl wait -n iacstack-quickstart iacstack/echo-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"PLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan echo-stack -n iacstack-quickstart
```

Approve only if the plan creates a Deployment and a Service named `iacstack-echo` and shows `2 to add, 0 to change, 0 to destroy`. Replace `PLAN_ID` with the ID you just reviewed for `echo-stack`.

```bash
kubectl iacstack approve echo-stack -n iacstack-quickstart --plan-id PLAN_ID
```

Wait for confirmation and query the Service. Expect `Hello from Kind`.

```bash
kubectl wait -n iacstack-quickstart iacstack/echo-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl get --raw /api/v1/namespaces/iacstack-quickstart/services/iacstack-echo:80/proxy/
```

{{< kind-example "end" >}}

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

Check for `metadata.annotations.message: Hello from Tekton` and `automountServiceAccountToken: false`.

{{< engine-part "end" >}}

## 8. Delete the cluster created with Kind {#cleanup}

**If you used an existing cluster, skip this command.** Lab resources and volumes remain in the cluster. Follow your environment’s cleanup procedure.

This deletes the test cluster and all its state volumes.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

---
title: Quickstart Kind · Terraform
linkTitle: Quickstart Kind · Terraform
description: Deploy NGINX with Terraform, approve the plan and correct drift using Argo Workflows or Tekton Pipelines.
weight: 8
aliases:
  - /docs/getting-started/quickstart-kubernetes/
  - /docs/getting-started/quickstart-nginx/
---

In this lab, you deploy NGINX on Kubernetes with Terraform. Choose **Argo Workflows** or **Tekton Pipelines** in step 2. Both engines use the same `IaCStack` and module.

Review the plan in your terminal, approve the creation of two replicas and open the NGINX page. Then scale to five replicas and approve the drift correction back to two.

The runners are examples. [Use your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}) while preserving the profile contract.

## 1. Prepare the cluster {#plugin-download}

[Install the v0.9.2 plugin]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) if needed. Use Bash with curl, kubectl and Helm 3+. Stay in the same terminal and stop if a command fails.

**Already have a Kubernetes test cluster?** Skip Kind creation and check the context and StorageClass below. Use an isolated cluster with dynamic volume provisioning, repository access and permission to install CRDs and RBAC. Reserve the `argo` or `tekton` namespace for execution.

For a local cluster, use Docker and the [latest stable Kind release](https://github.com/kubernetes-sigs/kind/releases/latest). Without `--image`, Kind uses the default image for your installed version. Use **Kind v0.33.0 with Kubernetes v1.37.0**. The Tekton release in this guide requires Kubernetes 1.28 or later.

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

Select an engine to update the remaining steps. If already installed, check the version and create the execution namespace only if missing.

{{< engine-tabs >}}

{{< engine-part "argo" >}}

The lab runner can read stacks and create claims in every namespace. Anyone who can read the Argo Workflow can see the plan text. Use only trusted modules and sample data.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo --create-namespace --wait
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

The runner can read stacks and create claims in every namespace. Use Tekton v1.20.0 as shown. The controller checks the registered Pipeline digest. This lab stores the plan text in an immutable Secret in the `tekton` namespace. Anyone who can read that Secret can see the plan. Use only trusted modules and sample data.

```bash
kubectl apply -f https://github.com/tektoncd/pipeline/releases/download/v1.20.0/release.yaml
kubectl -n tekton-pipelines wait --for=condition=Available --timeout=5m \
  deployment/tekton-pipelines-controller deployment/tekton-pipelines-webhook
kubectl create namespace tekton
```

{{< engine-part "end" >}}

## 3. Install IaC Stack Controller {#step-3}

Use a test cluster without older CRDs. Helm does not upgrade existing CRDs. The runner needs access to download and verify Terraform 1.17.3.

{{< engine-part "argo" >}}

The Helm flag `-n iacstack-system` selects where to install the controller. You can choose another namespace at installation. In v0.9.2, `-f` configures the `terraform-manual` alias to use the template and the `iacstack-runner` account in `argo`. Stacks from any namespace can use this alias. Wait for `STATUS: deployed`.

{{< lab-file "v0.9.2/terraform-nginx/values.yaml" >}}

```bash
VERSION=v0.9.2
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/values.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

The Helm flag `-n iacstack-system` selects where to install the controller. You can choose another namespace at installation. In v0.9.2, `-f` configures the `terraform-manual` alias to use the Pipeline and the `iacstack-runner` account in `tekton`. Stacks from any namespace can use this alias. Wait for `STATUS: deployed`.

{{< lab-file "v0.9.2/terraform-nginx/tekton/values.yaml" >}}

```bash
VERSION=v0.9.2
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n iacstack-system --create-namespace --wait \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/tekton/values.yaml
```

{{< engine-part "end" >}}

## 4. Register the workflow {#step-4}

The runner checks out the [shared scripts](https://github.com/iacstack/iac-stack-controller/tree/89e074cbd56dc54305954f6fcf54a60e645a43a9/scripts) once per run at a fixed commit. Validation, plan, authorization and apply share the same volume. The intent module has a separate directory. The checkout includes `opa.sh` for optional OPA steps.

{{< engine-part "argo" >}}

- `resources.yaml` creates the runner ServiceAccount, RBAC, target namespace and state PVC. Permissions to modify Deployments, Services and ConfigMaps stay in `iacstack-quickstart`.
- `workflow.yaml` defines the Terraform plan, manual approval and application of the saved plan.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "v0.9.2/terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/workflow.yaml
```

{{< engine-part "end" >}}

{{< engine-part "tekton" >}}

- `resources.yaml` creates the runner ServiceAccount, RBAC, target namespace and state PVC. Permissions to modify Deployments, Services and ConfigMaps stay in `iacstack-quickstart`.
- `workflow.yaml` defines the Pipeline with the Terraform plan, manual approval and application of the saved plan.

{{< lab-file "terraform-nginx/tekton/resources.yaml" >}}
{{< lab-file "v0.9.2/terraform-nginx/tekton/workflow.yaml" >}}

```bash
kubectl apply \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx/tekton/resources.yaml \
  -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.2/terraform-nginx/tekton/workflow.yaml
```

{{< engine-part "end" >}}

## 5. Submit the intent {#step-5}

The `web-stack` intent uses `iacstack.io/v1beta1` and points to the [Terraform module in Git](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-nginx). The directory contains `main.tf` and `index.html`. `sourceRef.version` pins the module commit. Apply uses the same checkout as the approved plan. The stack checks for drift every two minutes.

{{< lab-file "beta/terraform-nginx/stack.yaml" >}}

Create the `web-stack` IaCStack in the `iacstack-quickstart` namespace created in step 4.

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/terraform-nginx/stack.yaml
```

## 6. Review and approve the plan {#review}

Keep the workflow UID and plan ID printed before the review.

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n iacstack-quickstart
```

For creation, check for `nginx:1.28-alpine`, two replicas and `3 to add, 0 to change, 0 to destroy`. Terraform creates a Deployment, a Service and the `iacstack-page` ConfigMap that supplies HTML to NGINX in `iacstack-quickstart`.

### Approve the reviewed plan {#decision}

Replace `PLAN_ID` with the reviewed ID. If the plan differs, [reject it or troubleshoot]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n iacstack-quickstart --plan-id PLAN_ID
```

## 7. Verify the result {#verified}

```bash
kubectl wait -n iacstack-quickstart iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl get iacstack web-stack -n iacstack-quickstart
kubectl get iacstack web-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

The table shows `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

Check the same UID, `Verified`, `In sync` and `2/2`. Open [the local page](http://127.0.0.1:18082) while the command below runs. Look for “Managed by Terraform” and stop forwarding with Ctrl+C.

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

{{< lab-example "Example: create a service with HashiCorp HTTP Echo" >}}

Compare this intent with step 5. Set `metadata.name` to `echo-stack` and `spec.sourceRef.path` to `examples/terraform-http-echo`. Keep the same `terraform-manual` workflow and permissions.

The [lab module](https://github.com/iacstack/iac-stack-controller/tree/{{% quickstart-ref %}}/examples/terraform-http-echo) creates a Deployment and a Service for [HashiCorp HTTP Echo](https://github.com/hashicorp/http-echo). It runs on Kind without AWS and leaves NGINX running. The intent below already includes these changes.

{{< lab-file "beta/terraform-http-echo/stack.yaml" "open" >}}

```bash
kubectl create -n iacstack-quickstart -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/beta/terraform-http-echo/stack.yaml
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

{{< lab-example "end" >}}

## 8. Clean up the lab {#cleanup}

**Existing cluster**. Follow [selective cleanup]({{< relref "/docs/getting-started/kind-cleanup" >}}). Preserve shared components.

**Kind created in step 1**. This command deletes the cluster and its volumes.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

**Next lab:** [Your first Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}). Start a fresh shell: the two-Stack example uses v0.9.2 and a separate cluster.

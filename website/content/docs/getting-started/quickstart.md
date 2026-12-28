---
title: Quickstart Kind
linkTitle: Kind
description: Deploy NGINX with Terraform and Argo Workflows, review the plan and correct drift.
weight: 10
aliases:
  - /docs/getting-started/quickstart-nginx/
---

Deploy a page with two replicas, scale to five in Kubernetes and approve the return to two. Use a disposable Kind cluster. The runner can read stacks and create claims in every namespace. Workflow readers can see the plan. Use trusted modules and test data only.

## 1. Create the cluster {#plugin-download}

[Install the v0.8.5 plugin]({{< relref "/docs/getting-started/install-cli" >}}) if needed. Use Bash with Docker, Kind, kubectl and Helm 3+. Stay in the same terminal and stop if a command fails.

```bash
kind create cluster --name iacstack-quickstart --wait 2m
kubectl config current-context
kubectl get storageclass
```

Check for the `kind-iacstack-quickstart` context and a StorageClass marked `(default)`.

## 2. Install Argo Workflows {#step-2}

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm \
  -n argo-workflows --create-namespace --wait
```

## 3. Install the IaC Stack Controller {#step-3}

The controller watches all namespaces. The `terraform-manual` alias uses one WorkflowTemplate in `argo-workflows`. This command also updates an earlier installation in this lab. Wait for `STATUS: deployed`.

{{< lab-file "terraform-nginx/values.yaml" >}}

```bash
LAB=https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-nginx
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.8.5 -n platform-system --create-namespace --wait \
  -f "$LAB/values.yaml"
```

## 4. Register the workflow {#step-4}

- `resources.yaml` creates the runner ServiceAccount, RBAC, target namespace and state PVC. Permissions to modify Deployments, Services and ConfigMaps stay in `iacstack-quickstart`.
- `workflow.yaml` defines the Terraform plan, manual approval and application of the saved plan.

{{< lab-file "terraform-nginx/resources.yaml" >}}
{{< lab-file "terraform-nginx/workflow.yaml" >}}

```bash
kubectl apply -f "$LAB/resources.yaml" -f "$LAB/workflow.yaml"
```

## 5. Load the module and create the stack {#step-5}

The immutable `nginx-module` ConfigMap holds `main.tf` and `index.html`. The `web-stack` stack selects this module and schedules a drift check every two minutes.

{{< lab-file "terraform-nginx/module.yaml" >}}
{{< lab-file "terraform-nginx/stack.yaml" >}}

```bash
kubectl create -f "$LAB/module.yaml" -f "$LAB/stack.yaml"
```

## 6. Review and approve the plan {#review}

Keep the workflow UID and plan ID printed before the review.

```bash
kubectl wait -n platform-system iacstack/web-stack --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan web-stack -n platform-system
```

For creation, check for `nginx:1.28-alpine`, two replicas and `3 to add, 0 to change, 0 to destroy`. Terraform creates a Deployment, a Service and a ConfigMap in `iacstack-quickstart`.

Replace `PLAN_ID` with the reviewed ID. If the plan differs, [reject it or troubleshoot]({{< relref "/docs/getting-started/quickstart-review" >}}).

```bash
kubectl iacstack approve web-stack -n platform-system --plan-id PLAN_ID
```

## 7. Check NGINX {#verified}

```bash
kubectl wait -n platform-system iacstack/web-stack --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=10m
kubectl iacstack status web-stack -n platform-system
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Check the same UID, `Verified`, `InSync` and `2/2`. Open [the local page](http://127.0.0.1:18082) while the command below runs. Look for “Managed by Terraform” and stop forwarding with Ctrl+C.

```bash
kubectl port-forward -n iacstack-quickstart svc/iacstack-demo 18082:80 --address 127.0.0.1
```

## 8. Trigger and correct drift {#drift}

Scale the Deployment directly. Terraform still declares two replicas.

```bash
kubectl scale deployment iacstack-demo --replicas=5 -n iacstack-quickstart
kubectl rollout status deployment/iacstack-demo -n iacstack-quickstart
kubectl get deployment iacstack-demo -n iacstack-quickstart
```

Check for `5/5`. [Repeat step 6](#review) to wait for the next `DriftCheck`. The interval starts when the previous execution ends. Approve with the **new ID** only if the plan reduces replicas from five to two with `0 to add, 1 to change, 0 to destroy`. [Repeat the checks](#verified) and confirm `2/2`.

### Try another module

Create another ConfigMap in `argo-workflows` with a flat set of module files and a local backend. In a copy of `stack.yaml`, change the stack name, namespace and `sourceRef.repository` to `configmap://argo-workflows/NAME`. Use a simple name for `sourceRef.path` and keep `terraform-manual`. Each stack has its own state. Use unique resource names and adjust RBAC if the module needs other permissions.

## 9. Remove the lab {#cleanup}

This deletes the test cluster and all its state volumes.

```bash
test "$(kubectl config current-context)" = kind-iacstack-quickstart &&
  kind delete cluster --name iacstack-quickstart
```

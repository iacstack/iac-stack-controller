---
title: Install with Helm
description: Install the controller from an OCI chart and configure a workflow on an existing Argo cluster.
weight: 10
---

Argo Workflows must already be installed. The IaC Stack Controller chart installs the controller, its configuration, the IaCStack CRD, and namespace-scoped permissions. WorkflowTemplates, runner images, and workflow ServiceAccounts are selected and managed separately.

The commands below use the alpha release `v0.1.0-alpha.1` and its corresponding OCI chart. The release images target Linux/amd64. Use Helm 3 or later, kubectl, curl and a Bash-compatible shell. For a complete disposable-cluster walkthrough, follow [Get started]({{< relref "/docs/getting-started" >}}). For local builds, see the [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}).

## Kubernetes cluster requirements

This is the distribution-independent installation path for an existing Kubernetes cluster, including managed or self-managed environments. No Kind commands or AWS credentials are required to install the controller. Use an authorized sandbox context, compatible Kubernetes/Argo versions, Linux/amd64 schedulable nodes, registry access and permissions to install CRDs, RBAC and workloads. The example also needs access to its source repository and IaC provider registry.

Use isolated namespaces and a separate release if another controller or stack already owns these resources. For multi-step PVC examples, provision an appropriate StorageClass. For actual cloud resources, configure identity, backend and network access in the workflow, not in the controller. See [EKS integration example]({{< relref "/docs/getting-started/eks" >}}).

## 1. Check your Argo installation

Select the intended Kubernetes context. Confirm that the Argo controller watches the namespace where the workflow will run. The quickstart values use `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

If Argo is missing, install it in the selected sandbox cluster (do not run the Kind creation or context-selection commands):

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
```

## 2. Install the chart with the direct workflow values

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.1.0-alpha.1
APP_VERSION=v0.1.0-alpha.1

mkdir -p quickstart
cd quickstart
{{< quickstart-assets "controller-config.yaml,workflow.yaml,stack.yaml" >}}

helm upgrade --install iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --create-namespace --values controller-config.yaml \
  --wait --timeout 4m
```

For your own workflow, declare each alias in `workflows`, with its Argo namespace, template, ServiceAccount and [contract outputs]({{< relref "/docs/reference/execution-contract" >}}). Create the target namespaces first. The chart grants the controller access to the stack namespace and each configured workflow namespace. In a multi-workflow installation, `defaultWorkflow` selects the alias for stacks that omit `spec.workflowRef.name`.

## 3. Run the direct workflow

```bash
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|" workflow.yaml |
  kubectl apply -f -
kubectl apply -f stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

After the stack is ready, stop the watch and check the target.

```bash
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

The output should be `Hello from IaCStack`. For Terraform, set the workflow image to `ghcr.io/iacstack/iacstack-runner-terraform:$APP_VERSION` and `IAC_ENGINE` to `terraform` in the workflow file before applying it.

The example automatically applies changes in its lab namespace. Delete the disposable Kind cluster once finished, or follow the [upgrade and uninstall guide]({{< relref "/docs/operations/helm-lifecycle" >}}) for a shared cluster.

Continue with the [consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) using the same authorized sandbox context; do not delete an existing Kubernetes cluster to clean up a lab.

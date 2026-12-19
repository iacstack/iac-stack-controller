---
title: Install on Kubernetes
description: Install the controller from an OCI chart and configure a workflow on an existing Argo cluster.
weight: 20
---

This is the common Helm-based installation for Kind and any compatible existing Kubernetes cluster. Argo Workflows is required; install it in step 1 if it is missing. The IaC Stack Controller chart installs the controller, its configuration, the release’s bundled CRDs, and namespace-scoped permissions. WorkflowTemplates, runner images, and workflow ServiceAccounts are selected and managed separately.

The commands below use release `v0.1.1` and its corresponding OCI chart. The release images target Linux/amd64. Use Helm 3 or later, kubectl, curl and a Bash-compatible shell. For a complete disposable-cluster walkthrough, follow [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}). For local builds, see the [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}).

## Kubernetes cluster requirements

The installation is distribution-independent and works conceptually in managed or self-managed Kubernetes environments. No Kind commands or AWS credentials are required to install the controller. Use an authorized sandbox context, compatible Kubernetes/Argo versions, Linux/amd64 schedulable nodes, registry access and permissions to install CRDs, RBAC and workloads. The example also needs access to its source repository and IaC provider registry.

Use isolated namespaces and a separate release if another controller or stack already owns these resources. For multi-step PVC examples, provision an appropriate StorageClass. For actual cloud resources, configure identity, backend and network access in the workflow, not in the controller. See [EKS lab setup]({{< relref "/docs/eks-labs" >}}).

## 1. Check your Argo installation

Select the intended Kubernetes context. Confirm that the Argo controller watches the namespace where the workflow will run. The quickstart values use `argo-workflows`.

```bash
kubectl config current-context
kubectl get namespace argo-workflows
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io
```

If Argo is missing, install it in the selected sandbox cluster (do not run the Kind creation or context-selection commands):

```bash
{{< quickstart-command "argo" >}}
```

The command installs [Argo Workflows v4.1.7](https://github.com/argoproj/argo-workflows/releases/tag/v4.1.7) using Helm chart `2.0.20`.

## 2. Install the chart with the direct workflow values

**Download the YAML and runner script.** These commands only save local files. They do not execute the runner script or create cluster resources.

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
```

**Select the version and install the controller.** The `controller-config.yaml` file registers the `direct` alias. On a fresh install, Helm installs the controller and the CRDs bundled in the selected chart, but not the pipeline. The v0.1.1 chart bundles `IaCStack` and `IaCStackApproval`; v0.2.0 adds `IaCStackReconcileRequest` for delegated reconciliation. Direct apply uses only the `IaCStack` resource. On an existing release, follow the [Helm lifecycle guide]({{< relref "/docs/operations/helm-lifecycle" >}}) before upgrading; Helm does not update CRDs.

```bash
{{< quickstart-command "versions" >}}
```

```bash
{{< quickstart-command "install" >}}
```

For your own workflow, declare each alias in `workflows`, with its Argo namespace, template, ServiceAccount and [contract outputs]({{< relref "/docs/reference/execution-contract" >}}). Create the target namespaces first. The chart grants the controller access to the stack namespace and each configured workflow namespace. In a multi-workflow installation, `defaultWorkflow` selects the alias for stacks that omit `spec.workflowRef.name`.

## 3. Run the direct workflow

**Render the YAML locally.** Kustomize copies the runner script into a ConfigMap and updates the WorkflowTemplate reference. This does not apply anything.

```bash
{{< quickstart-command "render" >}}
```

**Choose one engine.** Run either the first command for OpenTofu or the second for Terraform. They only set the runner image and, for Terraform, the value of `IAC_ENGINE`. Open `workflow-release.yaml` to inspect what will be applied.

```bash
{{< quickstart-command "runner" >}}
```

```bash
{{< quickstart-command "terraform" >}}
```

**Install the workflow.** This applies the WorkflowTemplate, ServiceAccount, lab permissions and script ConfigMap. It does not create a stack.

```bash
{{< quickstart-command "apply-workflow" >}}
```

**Submit the intent.** Open `stack.yaml`. The alias is in `spec.workflowRef.name` and the message is in `spec.inputs.message`. Applying this file creates one `IaCStack` resource, not another CRD. The controller then starts the Argo workflow.

```bash
{{< quickstart-command "apply-stack" >}}
```

Once the stack is ready, check the Workflow and the target.

```bash
{{< quickstart-command "first" >}}
```

The output should be `Hello from IaCStack`.

The example automatically applies changes in its lab namespace. If you created a Kind cluster, return to [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}) for cleanup. In an existing cluster, follow the [upgrade and uninstall guide]({{< relref "/docs/operations/helm-lifecycle" >}}) and remove only resources you own.

Continue with the [workflow guides]({{< relref "/docs/tutorials" >}}) using the same authorized sandbox context; do not delete an existing Kubernetes cluster to clean up a lab.

---
title: Install on Kubernetes
description: Install the controller from an OCI chart and configure a workflow on an existing Argo cluster.
weight: 20
---

This is the common Helm-based installation for Kind and any compatible existing Kubernetes cluster. Argo Workflows is required; install it in step 1 if it is missing. The IaC Stack Controller chart installs the controller, its configuration, the IaCStack CRD, and namespace-scoped permissions. WorkflowTemplates, runner images, and workflow ServiceAccounts are selected and managed separately.

The commands below use the alpha release `v0.1.0-alpha.2` and its corresponding OCI chart. The release images target Linux/amd64. Use Helm 3 or later, kubectl, curl and a Bash-compatible shell. For a complete disposable-cluster walkthrough, follow [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}). For local builds, see the [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}).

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

```bash
{{< quickstart-command "controller" >}}
```

For your own workflow, declare each alias in `workflows`, with its Argo namespace, template, ServiceAccount and [contract outputs]({{< relref "/docs/reference/execution-contract" >}}). Create the target namespaces first. The chart grants the controller access to the stack namespace and each configured workflow namespace. In a multi-workflow installation, `defaultWorkflow` selects the alias for stacks that omit `spec.workflowRef.name`.

## 3. Run the direct workflow

```bash
{{< quickstart-command "prepare" >}}
```

OpenTofu is the default. If you prefer Terraform, run this command before applying:

```bash
{{< quickstart-command "terraform" >}}
```

```bash
{{< quickstart-command "run" >}}
```

Once the stack is ready, check the Workflow and the target.

```bash
{{< quickstart-command "first" >}}
```

The output should be `Hello from IaCStack`.

The example automatically applies changes in its lab namespace. If you created a Kind cluster, return to [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}) for cleanup. In an existing cluster, follow the [upgrade and uninstall guide]({{< relref "/docs/operations/helm-lifecycle" >}}) and remove only resources you own.

Continue with the [consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) using the same authorized sandbox context; do not delete an existing Kubernetes cluster to clean up a lab.

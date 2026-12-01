---
title: Get started
description: Install Argo Workflows and the controller, then reconcile a ConfigMap in Kind.
weight: 10
---

Install Argo Workflows and IaC Stack Controller in an isolated cluster. You will register an Argo workflow, apply an `IaCStack`, and watch OpenTofu create and update a ConfigMap. The example keeps state in Kubernetes and uses no cloud credentials.

At the end, you will see three objects: the `IaCStack` you declared, the Argo `Workflow` created for that attempt, and the `ConfigMap` the workflow manages. Changing an input on the stack starts a new execution. You can check each stage independently as you go.

**Prerequisites.** Docker (or another supported Kind container provider), Kind, kubectl, Helm 3 or later, curl and a Bash-compatible shell. Use a Linux/amd64 cluster: the initial release images target this architecture. This guide pulls the versioned OCI chart and runner image from GHCR; no source checkout or local image build is required. For an existing cluster, see [Install with Helm]({{< relref "/docs/getting-started/helm" >}}). For development builds, see the [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}).

## Choose your environment

**Kind is optional.** This quickstart creates a disposable Kubernetes cluster with container-based nodes, so you can learn without cloud credentials. The controller, CRD, Helm chart and execution contract do not depend on Kind.

- New local lab: continue below.
- Existing Kubernetes cluster: use [Install with Helm]({{< relref "/docs/getting-started/helm" >}}); do not create or delete a Kind cluster.
- Amazon EKS: follow the same Helm installation and see [EKS integration example]({{< relref "/docs/getting-started/eks" >}}) for workload identity, storage and AWS state.

The initial release images require Linux/amd64 nodes. Compatibility with every Kubernetes distribution is not yet certified. Check the Argo and controller prerequisites on your target cluster.

## Installation order

Argo Workflows and IaC Stack Controller have separate installations. Start with Argo or reuse a healthy installation, install the controller, register and apply the WorkflowTemplate, then create the first stack. Each component has its own Helm release. Apply the template and stack after the controller is ready.

[Understand WorkflowTemplates and aliases]({{< relref "/docs/how-it-works/argo-workflows" >}})

## 1. Install Argo Workflows

Create a disposable cluster, select its context, and install the Argo Helm chart.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io --timeout=120s
```

The Helm release provides the workflow controller and CRDs. Argo will create the Pods that run the example pipeline. The Argo controller and IaC Stack Controller have separate roles in the lab.

If your development cluster already has Argo in the `argo-workflows` namespace, confirm its controller watches that namespace and that the CRDs are established.

## 2. Select a release and download the example manifests

Use the same release for the controller chart and runner image. The chart version omits the `v` prefix; the image tag includes it. The following example uses the alpha release `v0.1.0-alpha.1`.

```bash
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.1.0-alpha.1
APP_VERSION=v0.1.0-alpha.1

mkdir -p iacstack-quickstart
cd iacstack-quickstart
{{< quickstart-assets "controller-config.yaml,workflow.yaml,stack.yaml" >}}
```

The example WorkflowTemplate is a source fixture; the next steps replace its local development image reference with the selected release image.

## 3. Install the controller and configure the alias

Pass the [example configuration]({{< site-asset "examples/quickstart/controller-config.yaml" >}}) as chart values. It registers the `direct` alias for the `iacstack-quickstart-direct` WorkflowTemplate.

```bash
helm upgrade --install iacstack-controller "$CHART" --version "$CHART_VERSION" \
  --namespace platform-system --create-namespace \
  --values controller-config.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
```

The controller watches stacks in `platform-system`. The registered template runs in `argo-workflows` and uses the `iacstack-quickstart` namespace for the ConfigMap and its state. The `direct` alias validates, plans and applies automatically in this disposable environment.

## 4. Apply the WorkflowTemplate

The [workflow manifest]({{< site-asset "examples/quickstart/workflow.yaml" >}}) creates the lab namespace and a ServiceAccount scoped to the target, state, and Argo task results. The WorkflowTemplate defines the pipeline used when a stack selects `direct`. Use the matching release runner image rather than the local development tag.

```bash
sed "s|iacstack-runner-opentofu:local|ghcr.io/iacstack/iacstack-runner-opentofu:$APP_VERSION|" workflow.yaml > workflow-release.yaml
kubectl apply -f workflow-release.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct
```

For Terraform instead, edit `workflow-release.yaml` before applying it: use `ghcr.io/iacstack/iacstack-runner-terraform:$APP_VERSION` (substitute the actual tag) and set `IAC_ENGINE` to `terraform`. The controller chart is unchanged.

## 5. Apply the stack and inspect the result

The manifest connects three things: the source, the registered workflow alias, and the input we want to manage.

```yaml
{{< quickstart-stack >}}
```

```bash
kubectl apply -f stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

The [stack manifest]({{< site-asset "examples/quickstart/stack.yaml" >}}) selects `direct` and points to a small [OpenTofu module]({{< site-asset "examples/quickstart/module/main.tf" >}}). The workflow resolves the Git branch to a commit for the attempt. When the execution finishes, stop the watch and check the workflow and managed ConfigMap.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

The last command should print `Hello from IaCStack`. The stack status shows the result and the name of the Argo workflow. The Argo workflow shows the runner's validate, plan and apply output, and the ConfigMap confirms the result in Kubernetes.

If the stack stays pending, run `kubectl -n platform-system describe iacstack hello-stack` and confirm that the `direct` alias and WorkflowTemplate are registered. If Argo created a workflow but the runner never started, inspect its Pod and check the versioned image references, the node architecture, and GHCR access. [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [Argo Workflows UI]({{< relref "/docs/operations/argo-ui" >}})

Continue to the [direct apply tutorial]({{< relref "/docs/tutorials/direct-apply" >}}) to update the message and observe another reconciliation.

Before cleaning up, try [creating your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) in this cluster. It uses the files and release variables you already prepared.

## 6. Clean up

When finished, remove the disposable cluster. This removes the ConfigMap and state that were created inside it.

```bash
kind delete cluster --name iacstack-quickstart
```

[Architecture]({{< relref "/docs/architecture" >}}) · [Workflow tutorials]({{< relref "/docs/tutorials" >}}) · [Development test suite]({{< relref "/docs/operations/kind-test-suite" >}})

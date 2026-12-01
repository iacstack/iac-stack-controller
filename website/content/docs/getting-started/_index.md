---
title: Get started
description: Install Argo Workflows and the controller, then reconcile a ConfigMap in Kind.
weight: 10
---

Install Argo Workflows and IaC Stack Controller in an isolated cluster. You will register an Argo workflow, apply an `IaCStack`, and watch OpenTofu create and update a ConfigMap. The example keeps state in Kubernetes and uses no cloud credentials.

At the end, you will see three objects: the `IaCStack` you declared, the Argo `Workflow` created for that attempt, and the `ConfigMap` the workflow manages. Changing an input on the stack starts a new execution. You can check each stage independently as you go.

**Prerequisites.** Docker with Buildx, Kind, kubectl, Helm, Git and curl. The controller installation below uses locally built images and Kustomize while the release chart is being prepared.

## Installation order

Argo Workflows and IaC Stack Controller have separate installations. Start with Argo or reuse a healthy installation, install the controller, register and apply the WorkflowTemplate, then create the first stack. The release installation will use two Helm releases. This guide installs the controller with Kustomize from source while its chart is being prepared. In both paths, apply the template and stack after the controller is ready.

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

If your development cluster already has Argo in the `argo-workflows` namespace, confirm its controller watches that namespace and that the CRDs are established. The local image-loading commands below target Kind.

## 2. Build and load the two images

```bash
git clone https://github.com/iacstack/iac-stack-controller.git
cd iac-stack-controller
docker build -t iacstack-controller:local .
docker buildx build --load --target runner-opentofu -t iacstack-runner-opentofu:local .
kind load docker-image --name iacstack-quickstart \
  iacstack-controller:local iacstack-runner-opentofu:local
```

The controller image observes `IaCStack` resources. The runner image is used by the Argo workflow and contains OpenTofu, Git, jq and the `iacstack` CLI.

To run the same example with Terraform, build and load the `runner-terraform` target as `iacstack-runner-terraform:local`. In the downloaded `quickstart/workflow.yaml`, set the script image to that tag and set `IAC_ENGINE` to `terraform` before applying the workflow.

## 3. Install the controller and configure the alias

Download the [workflow and permissions]({{< site-asset "examples/quickstart/workflow.yaml" >}}), the [controller configuration]({{< site-asset "examples/quickstart/controller-config.yaml" >}}) and the [Kustomize overlay]({{< site-asset "examples/quickstart/kustomization.yaml" >}}). The overlay configures the `direct` alias in the controller. The alias points to the `iacstack-quickstart-direct` template in the Argo namespace.

```bash
mkdir -p quickstart
cd quickstart
{{< quickstart-assets "workflow.yaml,controller-config.yaml,kustomization.yaml,stack.yaml" >}}
cd ..
kubectl create namespace platform-system --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k quickstart
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl -n platform-system rollout status deployment/iacstack-controller --timeout=180s
```

The controller watches stacks in `platform-system`. The registered template runs in `argo-workflows` and uses the `iacstack-quickstart` namespace for the ConfigMap and its state. The `direct` alias validates, plans and applies automatically in this disposable environment.

## 4. Apply the WorkflowTemplate

The [workflow manifest]({{< site-asset "examples/quickstart/workflow.yaml" >}}) creates the lab namespace and a ServiceAccount scoped to the target, state, and Argo task results. The WorkflowTemplate defines the pipeline used when a stack selects `direct`.

```bash
kubectl apply -f quickstart/workflow.yaml
kubectl -n argo-workflows get workflowtemplate iacstack-quickstart-direct
```

## 5. Apply the stack and inspect the result

The manifest connects three things: the source, the registered workflow alias, and the input we want to manage.

```yaml
{{< quickstart-stack >}}
```

```bash
kubectl apply -f quickstart/stack.yaml
kubectl -n platform-system get iacstack hello-stack -w
```

The [stack manifest]({{< site-asset "examples/quickstart/stack.yaml" >}}) selects `direct` and points to a small [OpenTofu module]({{< site-asset "examples/quickstart/module/main.tf" >}}). The workflow resolves the Git branch to a commit for the attempt. When the execution finishes, stop the watch and check the workflow and managed ConfigMap.

```bash
kubectl -n argo-workflows get workflow -l iacstack.io/stack-name=hello-stack
kubectl -n iacstack-quickstart get configmap hello-stack -o jsonpath='{.data.message}'
```

The last command should print `Hello from IaCStack`. The stack status shows the result and the name of the Argo workflow. The Argo workflow shows the runner's validate, plan and apply output, and the ConfigMap confirms the result in Kubernetes.

If the stack stays pending, run `kubectl -n platform-system describe iacstack hello-stack` and confirm that the `direct` alias and WorkflowTemplate are registered. If Argo created a workflow but the runner never started, inspect its Pod and check that the two local images were loaded into the correct Kind cluster. [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) · [Argo Workflows UI]({{< relref "/docs/operations/argo-ui" >}})

Continue to the [direct apply tutorial]({{< relref "/docs/tutorials/direct-apply" >}}) to update the message and observe another reconciliation.

## 6. Clean up

When finished, remove the disposable cluster. This removes the ConfigMap and state that were created inside it.

```bash
kind delete cluster --name iacstack-quickstart
```

[Architecture]({{< relref "/docs/architecture" >}}) · [Workflow tutorials]({{< relref "/docs/tutorials" >}}) · [Development test suite]({{< relref "/docs/operations/kind-test-suite" >}})

---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

Use Kind to reconcile your first ConfigMap, without AWS credentials or local builds. The controller schedules the run, Argo executes the Workflow, and the runner plans and applies. See [who does what in the architecture]({{< relref "/docs/architecture" >}}). The example defaults to OpenTofu; you can choose Terraform in step 3.

## 1. Prepare the local cluster

Prerequisites: a running Docker or compatible Kind container provider, Kind, kubectl, Helm 3 or later, curl, and a Bash-compatible shell. Use Linux/amd64 nodes for the initial release.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Install Argo Workflows and the controller

Install Argo Workflows and wait for its Kubernetes APIs:

```bash
{{< quickstart-command "argo" >}}
```

Download the quickstart files and install the published controller chart. Stay in the same terminal and in the `quickstart` directory for the rest of this walkthrough.

**Download the YAML and runner script.** These commands only save local files. They do not execute the runner script or create cluster resources.

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
```

**Select the version and install the controller.** The `controller-config.yaml` file registers the `direct` alias, which connects the stack to its `WorkflowTemplate`. On a fresh install, Helm installs the controller and the CRDs bundled in the selected chart, but not the pipeline. The v0.1.1 chart bundles `IaCStack` and `IaCStackApproval`; v0.2.0 adds `IaCStackReconcileRequest` for delegated reconciliation. Direct apply uses only the `IaCStack` resource. On an existing release, follow the [Helm lifecycle guide]({{< relref "/docs/operations/helm-lifecycle" >}}) before upgrading; Helm does not update CRDs.

```bash
{{< quickstart-command "versions" >}}
```

```bash
{{< quickstart-command "install" >}}
```

## 3. Create your first ConfigMap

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

**Submit the intent.** Open `stack.yaml`. The alias is in `spec.workflowRef.name` and the message is in `spec.inputs.message`. Applying this file creates one `IaCStack` resource, not another CRD. The controller then starts the Argo workflow. See other intent fields in the [IaCStack API reference]({{< relref "/docs/reference/iacstack-api" >}}).

```bash
{{< quickstart-command "apply-stack" >}}
```

Check the Workflow and resulting ConfigMap:

```bash
{{< quickstart-command "first" >}}
```

Expected: the Argo Workflow is `Succeeded` and the ConfigMap prints `Hello from IaCStack`.

The runner validates, plans and applies in one Argo node, without approval or OPA. The Kubernetes backend stores state between runs; the resulting ConfigMap is the managed resource, not the state. See [how to preserve state when connecting your own pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}).

Open [workflow.yaml]({{< site-asset "examples/quickstart/workflow.yaml" >}}) to see how Argo calls [validate-plan-apply.sh]({{< site-asset "examples/quickstart/scripts/validate-plan-apply.sh" >}}). The [kustomization.yaml]({{< site-asset "examples/quickstart/kustomization.yaml" >}}) packages the script into a ConfigMap that the pod mounts read-only. The node log is enough here: there is no custom HTML or OPA.

## 4. Change the intent and verify the new execution

Change `spec.inputs.message` on the IaCStack, not the ConfigMap. Wait for the controller to observe the new generation and report `Ready=True` again.

```bash
{{< quickstart-command "patch" >}}
```

```bash
{{< quickstart-command "second" >}}
```

Expected: `Before` and `After` show different Workflow names, the new Workflow is `Succeeded`, and the ConfigMap prints `Hello from my first update`. If the names still match, give the controller time to register the change and check again.

### If the stack doesn't become ready

```bash
kubectl -n platform-system describe iacstack hello-stack
kubectl -n argo-workflows get workflows,pods
```

No Workflow? Check the stack events and confirm the `iacstack-quickstart-direct` WorkflowTemplate is in `argo-workflows`. Workflow failed? Open its failed node in the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}) or check the pod logs. For `ImagePullBackOff`, check GHCR access and Linux/amd64 node compatibility. For other causes, see [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

Kind regression log excerpts: the first apply created the ConfigMap; a later workflow updated its message. The automated test uses a different second message. [GitHub Actions run](https://github.com/iacstack/iac-stack-controller/actions/runs/46930491127/job/143637524707).

![Two succeeded workflows: the first created the ConfigMap and the second changed its message]({{< site-asset "diagrams/kind-quickstart-evidence.en.svg" >}})

## 5. Continue or clean up

**Next step:** [Create and register your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) to see how Argo, the runner, and IaC Stack work together in an approval flow.

You can also use the same cluster to [try approval, OPA, and drift]({{< relref "/docs/kind-labs" >}}) or [sync a stack from Git]({{< relref "/docs/tutorials/sync-from-git" >}}).

When finished, delete only the disposable cluster created in this guide:

```bash
kind delete cluster --name iacstack-quickstart
```

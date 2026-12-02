---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

Use Kind for a reproducible first experience, without AWS credentials or source image builds. Kind runs Kubernetes nodes in containers. Create a cluster and reconcile a ConfigMap with direct apply. Then use the same cluster for manual approval, OPA and drift. None of these steps requires EKS or AWS credentials. The example defaults to OpenTofu; you can choose Terraform in step 3.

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

```bash
{{< quickstart-command "controller" >}}
```

## 3. Create your first ConfigMap

Build the Argo manifest. This example uses OpenTofu by default. You don't need to install either engine on your computer.

```bash
{{< quickstart-command "prepare" >}}
```

**Optional: use Terraform instead.** Run this before applying the manifest. It changes the runner image and engine, not the controller.

```bash
{{< quickstart-command "terraform" >}}
```

Install the WorkflowTemplate and submit the IaCStack. Wait for the stack to report `Ready=True`.

```bash
{{< quickstart-command "run" >}}
```

Check the Workflow and resulting ConfigMap:

```bash
{{< quickstart-command "first" >}}
```

Expected: the Argo Workflow is `Succeeded` and the ConfigMap prints `Hello from IaCStack`.

The `stack.yaml` file selects the `direct` alias in `controller-config.yaml`. That alias points to the WorkflowTemplate installed from `workflow-release.yaml`. The runner validates, plans and applies the ConfigMap in the same Argo node, with no approval or OPA evaluation.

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

No Workflow? Check the stack events and confirm the `iacstack-quickstart-direct` WorkflowTemplate is in `argo-workflows`. Workflow failed? Open its failed node in the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}) or check the pod logs. For `ImagePullBackOff`, check GHCR access and Linux/amd64 node compatibility.

Kind regression log excerpts: the first apply created the ConfigMap; a later workflow updated its message. The automated test uses a different second message. [GitHub Actions run](https://github.com/iacstack/iac-stack-controller/actions/runs/46930491127/job/143637524707).

![Two succeeded workflows: the first created the ConfigMap and the second changed its message]({{< site-asset "diagrams/kind-quickstart-evidence.en.svg" >}})

## 5. Continue or clean up

Keep the same cluster to [try approval, OPA, and drift]({{< relref "/docs/kind-labs" >}}), [add a step to your workflow]({{< relref "/docs/tutorials/create-workflow" >}}), or [sync a stack from Git]({{< relref "/docs/tutorials/sync-from-git" >}}).

When finished, delete only the disposable cluster created in this guide:

```bash
kind delete cluster --name iacstack-quickstart
```

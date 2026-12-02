---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

Use Kind for a reproducible first experience, without AWS credentials or source image builds. Kind runs Kubernetes nodes in containers. Create a cluster and reconcile a ConfigMap with direct apply. Then use the same cluster for manual approval, OPA and drift. None of these steps requires EKS or AWS credentials.

## 1. Prepare the local cluster

Prerequisites: a running Docker or compatible Kind container provider, Kind, kubectl, Helm 3 or later, curl, and a Bash-compatible shell. Use Linux/amd64 nodes for the initial release.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Install the controller and try direct apply

Follow [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) in the cluster you just created, starting at step 1. The instructions install Argo Workflows if missing, pull the published controller chart and runner image, and create a ConfigMap. Keep the shell and downloaded files for subsequent tutorials.

Expected result: the IaCStack finishes successfully, Argo completes its workflow and the ConfigMap contains `Hello from IaCStack`.

The `stack.yaml` file selects the `direct` alias in `controller-config.yaml`. That alias points to the WorkflowTemplate installed from `workflow-release.yaml`. The runner validates, plans and applies the ConfigMap in the same Argo node, with no approval or OPA evaluation.

Open [workflow.yaml]({{< site-asset "examples/quickstart/workflow.yaml" >}}) to see how Argo calls [validate-plan-apply.sh]({{< site-asset "examples/quickstart/scripts/validate-plan-apply.sh" >}}). The [kustomization.yaml]({{< site-asset "examples/quickstart/kustomization.yaml" >}}) packages the script into a ConfigMap that the pod mounts read-only. The node log is enough here: there is no custom HTML or OPA.

## 3. Try approval, OPA and drift

Keep the cluster and your `quickstart` directory. Follow the [Kind labs]({{< relref "/docs/kind-labs" >}}) for manual approval, OPA decisions and recovery after an out-of-band ConfigMap change.

## 4. Clean up

Only delete the disposable Kind cluster you created for this quickstart. This removes the lab resources and their Kubernetes backend state.

```bash
kind delete cluster --name iacstack-quickstart
```

For an existing cluster, use the common installation guide and its scoped cleanup instructions instead.

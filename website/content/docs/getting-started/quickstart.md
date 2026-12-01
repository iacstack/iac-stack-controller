---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

Use Kind for a reproducible first experience, without AWS credentials or source image builds. Kind runs Kubernetes nodes in containers. You will create a cluster, use the shared Helm installation guide, reconcile a ConfigMap and remove the lab when finished.

## 1. Prepare the local cluster

Prerequisites: a running Docker or compatible Kind container provider, Kind, kubectl, Helm 3 or later, curl, and a Bash-compatible shell. Use Linux/amd64 nodes for the initial release.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Install and run your first stack

Follow [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) in the cluster you just created, starting at step 1. The instructions install Argo Workflows if missing, pull the published controller chart and runner image, and create a ConfigMap. Keep the shell and downloaded files for subsequent tutorials.

Expected result: the IaCStack finishes successfully, Argo completes its workflow and the ConfigMap contains `Hello from IaCStack`.

## 3. Continue learning

Keep the cluster to run [Direct apply]({{< relref "/docs/tutorials/direct-apply" >}}), [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) or [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}). The PVC-based consumer example requires a default dynamic StorageClass.

## 4. Clean up

Only delete the disposable Kind cluster you created for this quickstart. This removes the lab resources and their Kubernetes backend state.

```bash
kind delete cluster --name iacstack-quickstart
```

For an existing cluster, use the common installation guide and its scoped cleanup instructions instead.

---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

Create your first `IaCStack` in Kind: Argo runs a workflow that creates a ConfigMap. No AWS account or local image build needed.

**Prerequisites:** Docker or another Kind runtime, Kind, kubectl, Helm 3+, curl and Bash. Use Linux/amd64 nodes.

## 1. Create the cluster and install Argo

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
```

```bash
{{< quickstart-command "argo" >}}
```

## 2. Install IaC Stack

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.4.0
APP_VERSION=v0.4.0
{{< quickstart-command "install" >}}
```

## 3. Create and verify the ConfigMap

The chart installs the controller; the commands below install the workflow and submit the intent in `stack.yaml`.

```bash
{{< quickstart-command "render" >}}
{{< quickstart-command "runner" >}}
{{< quickstart-command "apply-workflow" >}}
{{< quickstart-command "apply-stack" >}}
{{< quickstart-command "first" >}}
```

Expect `Succeeded` and `Hello from IaCStack`. This uses OpenTofu. To use Terraform, replace only the `sed` command in the previous block with:

```bash
{{< quickstart-command "terraform" >}}
```

## 4. Continue or clean up

Keep the cluster to [try approval, OPA and drift]({{< relref "/docs/kind-labs" >}}) or [create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}). If it didn’t work, see [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

When finished, delete only this guide’s disposable cluster:

```bash
kind delete cluster --name iacstack-quickstart
```

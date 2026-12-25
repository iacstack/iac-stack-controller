---
title: Quickstart with Kind
description: Try the published release in a disposable local Kubernetes cluster.
weight: 10
---

**Recommended path:** [Manual approval quickstart]({{< relref "/docs/getting-started/manual-quickstart" >}}). This page preserves the existing procedure; do not substitute the gate or versions without qualification.


**Published Argo walkthrough**. These commands use the v0.6.0 chart and matching runner. See [installation and migration]({{< relref "/docs/operations/helm-lifecycle" >}}) before enabling new controls. Choosing Terraform or OpenTofu selects the IaC tool. Selecting a registered alias determines the orchestration engine.

**Local · No AWS · Set aside 10–15 min with prerequisites installed.**

Create your first `IaCStack` in Kind: Argo runs a workflow that creates a ConfigMap. No AWS account or local image build needed.

**Prerequisites:** Docker or another Kind runtime, Kind, kubectl, Helm 3+, curl and Bash. Use Linux/amd64 nodes.

## 1. Prepare the cluster and install

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
```

```bash
{{< quickstart-command "argo" >}}
```

Install the controller with the example alias:

```bash
{{< quickstart-command "files" >}}
```

```bash
cd quickstart
CHART=oci://ghcr.io/iacstack/charts/iacstack-controller
CHART_VERSION=0.6.0
APP_VERSION=v0.6.0
{{< quickstart-command "install" >}}
```

## 2. Create and verify the ConfigMap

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

## 3. Continue or clean up

**Next step: [Set up managed approval from the terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md).** This advanced guide configures a workflow with plan review. It’s different from the native Argo pause in the [Kind labs]({{< relref "/docs/kind-labs" >}}).

Optional: use the [status plugin to diagnose a run]({{< relref "/docs/operations/troubleshooting#stack-status" >}}). The first result above needs only built-in `kubectl`.

When finished, delete only this guide’s disposable cluster:

```bash
kind delete cluster --name iacstack-quickstart
```

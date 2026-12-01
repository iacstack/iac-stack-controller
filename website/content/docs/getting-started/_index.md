---
title: Get started
description: Install the controller and reconcile your first stack in a sandbox.
weight: 10
---

Start with an isolated Kind cluster. This walkthrough uses the test harness from the standalone import to build images, install Argo Workflows and the controller, and run a stack that manages a ConfigMap. It uses Kubernetes for state. The release chart and packaged tutorials are tracked separately.

## 1. Prepare the lab

Install Docker with Buildx, Kind, kubectl, Helm, Git and Python 3. Make sure Docker is running. Open an isolated terminal for the lab.

```bash
git clone --branch import-standalone-controller https://github.com/iacstack/iac-stack-controller.git
cd iac-stack-controller
python3 -m venv .venv
. .venv/bin/activate
python -m pip install PyYAML
```

## 2. Run your first stack

```bash
python tests/e2e/run.py --engine tofu --scenario independent --keep-cluster
```

Use `--engine terraform` to run the same lab with Terraform. The harness creates a unique cluster and prints its name and kubeconfig. Keep both for inspection and cleanup.

## 3. Follow the result

Set `KUBECONFIG` and `LAB_CLUSTER` to the values printed by the previous command.

```bash
kubectl config current-context
kubectl -n platform-system get iacstack
kubectl -n argo-workflows get workflow
kubectl -n e2e-target get configmap independent -o yaml
```

Look for the `independent` stack and its ConfigMap. The scenario also checks an input update and drift correction. Continue to [Direct apply]({{< relref "/docs/tutorials/direct-apply" >}}) to reproduce the input change yourself.

## 4. Clean up

```bash
kind delete cluster --name "$LAB_CLUSTER"
```

The cluster contains the lab's state, workloads and in-cluster fixtures. Keep it running while you work through the direct, manual approval and OPA tutorials.

## Use an existing Argo Workflows installation

Check which namespaces your Argo controller watches, and confirm the Workflow and WorkflowTemplate CRDs are established. Install the IaC Stack Controller separately, then apply the lab or your own WorkflowTemplate and ServiceAccount. The [source installation guide](https://github.com/iacstack/iac-stack-controller/blob/import-standalone-controller/docs/development-quickstart.md#use-an-existing-argo-workflows-installation) shows the current Kustomize route.

For Helm distribution, Argo Workflows and the IaC Stack Controller use independent releases. In an empty cluster, install Argo first and wait for it to be healthy. In a cluster with Argo, start from the controller installation. Both paths register the workflow and then create the first stack.

[Architecture]({{< relref "/docs/architecture" >}}) · [Workflow tutorials]({{< relref "/docs/tutorials" >}})

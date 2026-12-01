---
title: Getting Started
description: Choose a local quickstart, an existing Kubernetes cluster, or the AWS integration guide.
weight: 10
---

IaC Stack Controller runs on Kubernetes. Helm is the installation method for the controller, whether you use Kind, a managed cluster, or a self-managed cluster. Kind and AWS are not product dependencies.

## Choose your environment

| Path | When to use it |
| --- | --- |
| [Quickstart with Kind]({{< relref "/docs/getting-started/quickstart" >}}) | First contact: create a disposable local Kubernetes cluster, install the release and run a ConfigMap example without cloud credentials. |
| [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) | You already have a Kubernetes cluster. Follow the common Helm installation and first-stack procedure. |
| [Amazon EKS Integration]({{< relref "/docs/getting-started/eks" >}}) | Use the common installation on EKS and configure AWS-specific workflow identity, S3 state and S3 artifacts. |

All three paths use the same chart, IaCStack API, controller, runner images and execution contract. The initial release targets Linux/amd64. Check the Kubernetes and Argo requirements in the installation guide; cross-distribution compatibility has not yet been certified.

## Common installation sequence

1. Select an isolated Kubernetes environment.
2. Install or verify Argo Workflows.
3. Install IaC Stack Controller through Helm with a registered workflow alias.
4. Apply the WorkflowTemplate and your first IaCStack.
5. Verify the IaCStack status, Argo workflow and managed resource.

The Kind quickstart links to the common installation procedure; the EKS guide adds AWS integrations only. After the first successful stack, explore [workflow tutorials]({{< relref "/docs/tutorials" >}}).

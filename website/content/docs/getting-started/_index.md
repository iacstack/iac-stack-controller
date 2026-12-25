---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

## Recommended learning path

Start with the manual approval scenario to understand intent, plan review and apply authorization. The existing installation and Kind quickstart still use direct apply for bootstrap; the manual-first executable quickstarts require separate qualification. Do not substitute runner versions or approval mechanisms in the published commands.

## Choose where to start

| Track | What you need | First result |
| --- | --- | --- |
| [Kubernetes: install on your cluster]({{< relref "/docs/getting-started/helm" >}}) | An authorized Kubernetes context, Helm, access to the required registries and Argo Workflows (installed or installable). | Run the direct workflow and create a ConfigMap. |
| [Kind: try it without AWS]({{< relref "/docs/getting-started/quickstart" >}}) | Docker or another Kind-compatible runtime, plus Kind, kubectl, and Helm. | The controller runs a workflow and creates a ConfigMap. Then try approval, OPA, and drift in the same cluster. |
| [EKS: run Terraform on AWS]({{< relref "/docs/eks-labs" >}}) | An existing sandbox EKS cluster, cluster access, Pod Identity, and S3 storage. The guide explains what to prepare. | A Security Group created by Terraform. Manual approval and OPA governance are available as separate exercises. |

Already have a Kubernetes cluster? Start with [the Helm installation guide]({{< relref "/docs/getting-started/helm" >}}). If you do not have one, the local quickstart provides a disposable environment. The labs are optional, independent learning tracks.

[Compare all labs by scenario]({{< relref "/docs/labs" >}}) or [learn what the controller does]({{< relref "/docs/concepts" >}}) before installing.

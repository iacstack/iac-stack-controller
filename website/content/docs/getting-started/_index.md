---
title: Getting Started
linkTitle: Getting Started
description: Choose a local Kind lab or the Terraform labs on EKS.
weight: 5
---

## Choose where to start

| Track | What you need | First result |
| --- | --- | --- |
| [Kind: try it without AWS]({{< relref "/docs/getting-started/quickstart" >}}) | Docker or another Kind-compatible runtime, plus Kind, kubectl, and Helm. | The controller runs a workflow and creates a ConfigMap. Then try approval, OPA, and drift in the same cluster. |
| [EKS: run Terraform on AWS]({{< relref "/docs/eks-labs" >}}) | An existing sandbox EKS cluster, cluster access, Pod Identity, and S3 storage. The guide explains what to prepare. | A Security Group created by Terraform. Manual approval and OPA governance are available as separate exercises. |

If this is your first time using the controller, start with **Kind**. The tracks are independent: you do not have to finish Kind before starting on EKS.

Already have Kubernetes and only need to install the controller? Use [the Helm installation guide]({{< relref "/docs/getting-started/helm" >}}). Kind and AWS are example environments, not product dependencies.

[Compare all labs by scenario]({{< relref "/docs/labs" >}}) or [learn what the controller does]({{< relref "/docs/concepts" >}}) before installing.

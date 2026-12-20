---
title: Hands-on Labs
description: Choose a local lab without a cloud account or run Terraform against AWS in an existing EKS sandbox.
weight: 10
aliases: ["/labs/"]
---

Pick an environment first, then choose what to observe. The two tracks are independent. If this is your first time with the controller, start with Kind.

| Environment | What you need | First result |
| --- | --- | --- |
| [Kind: no AWS]({{< relref "/docs/kind-labs" >}}) | A local container runtime, Kind, kubectl, and Helm on a Linux/amd64 setup for the release images. | Create a ConfigMap, edit one input, and watch the controller reconcile it. |
| [EKS: Terraform on AWS]({{< relref "/docs/eks-labs" >}}) | An existing sandbox EKS cluster, workload identity, and a private S3 bucket. The setup guide lists the required access. | Create a security group and verify it with the AWS CLI. |

## Choose a workflow to try

| I want to see… | Kind | EKS |
| --- | --- | --- |
| Apply a change without a pause | [Direct apply]({{< relref "/docs/getting-started/quickstart" >}}) | [Validate, Plan, Apply]({{< relref "/docs/eks-labs/direct-apply" >}}) |
| Review before applying | [Pause, approve or reject]({{< relref "/docs/kind-labs" >}}#1-manual-approval) | [Review the plan in HTML and approve or reject]({{< relref "/docs/eks-labs/manual-approval" >}}) |
| Let policy decide | [Compare Allow and Deny outcomes]({{< relref "/docs/kind-labs" >}}#2-opa-governance) | [Compare auto-apply, deny, and manual review]({{< relref "/docs/eks-labs/opa-governance" >}}) |
| Reconcile a change made outside the pipeline | [Change a ConfigMap and watch it recover]({{< relref "/docs/kind-labs" >}}#3-change-a-configmap-outside-the-workflow) | [Observe a governed drift check]({{< relref "/docs/eks-labs/opa-governance" >}}) |

Once you have a local run, [add a step to your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) or [deliver the stack from Git]({{< relref "/docs/tutorials/sync-from-git" >}}). These are optional extensions, not prerequisites.

{{< alpha-guide "labs/composable" >}}

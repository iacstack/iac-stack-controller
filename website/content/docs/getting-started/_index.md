---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

**First stack? [Start locally with Kind and Argo Workflows]({{< relref "/docs/getting-started/quickstart" >}}).** OpenTofu will create a ServiceAccount called `hello-stack` after you approve one addition. Read its annotation to confirm the result. No AWS account required.

## Choose one v0.8.0 quickstart

| Environment | Argo Workflows | Tekton Pipelines | What you need |
| --- | --- | --- | --- |
| Kind · PVC | [Argo · Kind]({{< relref "/docs/getting-started/quickstart" >}}) | [Tekton · Kind]({{< relref "/docs/getting-started/tekton-kind" >}}) | Docker. The guide creates the cluster. |
| Kubernetes · PVC | [Argo · Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Tekton · Kubernetes]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) | Isolated cluster with dynamic storage |
| EKS · S3 | [Argo · EKS]({{< relref "/docs/eks-labs/s3" >}}) | [Tekton · EKS]({{< relref "/docs/getting-started/tekton-eks" >}}) | AWS sandbox, Pod Identity and S3. Charges apply. |

**Argo Workflows** uses a template from the release. **Tekton Pipelines** runs without Argo and needs a [kit and extended runner]({{< relref "/docs/getting-started/tekton-setup" >}}). Argo CD is optional for [GitOps delivery]({{< relref "/docs/tutorials/sync-from-git" >}}).

Each guide includes cluster access, CLI installation and cleanup. Register the workflow before creating the `IaCStack`. Check `status` and `steps`, read the pending `plan`, then approve only the change you reviewed. Verify `Verified` and check the actual ServiceAccount or AWS security group.

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

IaC Stack coordinates infrastructure provisioning and operations through Kubernetes without replacing Terraform, OpenTofu or your workflow engine.

In each of these six guides you will register automation, declare a stack, review the plan, approve the change, and verify the resulting resource. You will also learn to clean up the lab.

**IaC Stack v0.8.0 · Manual approval · Argo Workflows or Tekton Pipelines**

Start with **Kind** if you do not have a cluster. Choose existing Kubernetes if your platform provides a StorageClass. Choose EKS to try Terraform with AWS and S3 state. All guides use the [v0.8.0 CLI]({{< relref "/docs/getting-started/install-cli" >}}).

## Quickstarts with Argo Workflows

Argo is the default engine. The guides use a release WorkflowTemplate that you inspect and register before declaring the stack.

| Quickstart | What you create | State backend |
| --- | --- | --- |
| [1. Kind · PVC]({{< relref "/docs/getting-started/quickstart" >}}) | ServiceAccount with OpenTofu, no AWS | Local PVC |
| [2. Kubernetes · PVC]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | ServiceAccount with OpenTofu | PVC via StorageClass |
| [3. EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) | Security group without rules with Terraform | S3 |

## Quickstarts with Tekton Pipelines

Tekton is a supported, explicitly configured engine. A Tekton-only installation does not require Argo. On the first installation, follow the [platform setup]({{< relref "/docs/getting-started/tekton-setup" >}}); then use the CLI to generate the Pipeline, validate its contract, version it and register the definition.

| Quickstart | What you create | State backend |
| --- | --- | --- |
| [1. Kind · PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) | ServiceAccount with OpenTofu, no AWS | Local PVC |
| [2. Kubernetes · PVC]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) | ServiceAccount with OpenTofu | PVC via StorageClass |
| [3. EKS · S3]({{< relref "/docs/getting-started/tekton-eks" >}}) | Security group without rules with Terraform | S3 |

> The EKS guides use real AWS resources and can incur charges. Use a sandbox account. Argo with S3 also uses private plan artifacts.

## What happens in every Quickstart

1. Check the environment and install the CLI.
2. Prepare the engine, controller, execution identity and state backend.
3. Inspect and register the workflow.
4. Declare the stack intent.
5. Review and approve the current plan.
6. Verify execution and the actual resource.
7. Observe drift where the guide covers it and clean up the lab as directed.

Human approval applies to the reviewed plan; execution still requires technical authorization from the controller. Use the plugin, chart and runner from the same version.

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Periodic reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

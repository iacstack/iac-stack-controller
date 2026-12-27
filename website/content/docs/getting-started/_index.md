---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

**IaC Stack v0.8.0**

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.8.0 plugin, chart and runner together.

| Environment | Argo Workflows | Experimental Tekton |
| --- | --- | --- |
| Kind · PVC | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kind" >}}) |
| Kubernetes · StorageClass | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) |
| EKS · S3 | [Create security group]({{< relref "/docs/eks-labs/s3" >}}) | [Create security group]({{< relref "/docs/getting-started/tekton-eks" >}}) |

Start with Kind to try the controller without AWS. On existing Kubernetes, choose an available StorageClass. Both guides use OpenTofu. On EKS, Terraform creates one security group without rules. S3 stores Terraform state and, for Argo, private artifacts. Use a sandbox account. AWS charges apply.

Approval applies to the reviewed plan. Before changing the resource, the runner still needs controller authorization and a successful claim.

## The same journey in every environment

1. Check the environment and install the CLI.
2. Prepare the engine, controller, execution identity and state backend.
3. Inspect and register the WorkflowTemplate or Pipeline.
4. Submit the stack intent.
5. Review and approve the current plan.
6. Verify both the execution and the actual resource.
7. Optionally observe drift, then destroy the target and clean only the lab-owned resources.

Choose **Argo + Kind** for a first run without AWS or a custom runner build. Tekton is experimental and needs a platform-prepared runner image and reviewed kit before the short operator guide; this preparation is part of the first installation, not a hidden automatic action.

## What you register

- **Argo** uses a release WorkflowTemplate. Review the YAML and register the template before creating the stack. On EKS, read the private plan through Argo Server.
- **Tekton** uses the CLI to generate the Pipeline. Complete the [platform setup]({{< relref "/docs/getting-started/tekton-setup" >}}), test the contract and commit the Pipeline before submitting intent.

To [generate a workflow locally]({{< relref "/docs/getting-started/generate" >}}), choose the engine and backend. The offline test requires no cluster access.

## Configuration and next steps

[Install with Helm]({{< relref "/docs/getting-started/helm" >}}) · [Approval and permissions]({{< relref "/docs/operations/approval" >}})

After understanding approval, compare [Direct, OPA and drift]({{< relref "/docs/labs" >}}), [periodic reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).

For platform administration, see [identity and RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [architecture]({{< relref "/docs/architecture" >}}) and [workflow registration]({{< relref "/docs/tutorials/create-workflow" >}}).

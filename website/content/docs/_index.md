---
title: Documentation
type: docs
weight: 1
---

IaC Stack coordinates infrastructure changes from intents in the Kubernetes API. Argo runs the workflow, which owns the tools, identities, and rules.

## Start here

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.8.0 plugin, chart and runner together.

| Environment | Argo Workflows | Experimental Tekton |
| --- | --- | --- |
| Kind · PVC | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kind" >}}) |
| Kubernetes · StorageClass | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) |
| EKS · S3 | [Create security group]({{< relref "/docs/eks-labs/s3" >}}) | [Create security group]({{< relref "/docs/getting-started/tekton-eks" >}}) |

Start with Kind to try the controller without AWS. On existing Kubernetes, choose an available StorageClass. Both guides use OpenTofu. On EKS, Terraform creates one security group without rules. S3 stores Terraform state and, for Argo, private artifacts. Use a sandbox account. AWS charges apply.

[Evaluate the adoption requirements]({{< relref "/docs/tutorials/evaluating-adoption" >}}).

## Reference architectures

[Explore eight reference designs]({{< relref "/docs/reference-architectures" >}}): platform topologies, governed provisioning, Day 2, self-service and event-driven workflows.

## Operations and CLI

[Diagnose a stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) or see the [Helm lifecycle guide]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Technical reference

[Read the API and contract]({{< relref "/docs/reference" >}}) before integrating a workflow or configuring access.

## Hands-on learning paths

- [Operator CLI]({{< relref "/docs/reference/operator-cli" >}}): inspect status, steps, logs and approvals.
- [On-demand executions]({{< relref "/docs/reference/run-requests" >}}) and [reconciliation triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): understand Day 2 operations.

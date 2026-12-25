---
title: Documentation
type: docs
weight: 1
---

IaC Stack coordinates infrastructure changes from intents in the Kubernetes API. Argo runs the workflow, which owns the tools, identities, and rules.

## Start here

Choose one guide and follow it through cleanup. Both previews use managed manual approval and await validation in a clean environment. Review the plain-text plan in your terminal and decide whether the workflow may proceed.

- **[Kind quickstart · no AWS]({{< relref "/docs/getting-started/quickstart" >}})** — create a ConfigMap with OpenTofu in a disposable local cluster. Use kubectl to review and decide.
- **[EKS quickstart · AWS]({{< relref "/docs/eks-labs" >}})** — create a security group with Terraform on an existing EKS cluster. Use a disposable AWS account, broad runner permissions, the plugin and HTTPS access to Argo Server. AWS charges apply.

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

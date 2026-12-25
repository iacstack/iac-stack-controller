---
title: Documentation
type: docs
weight: 1
---

IaC Stack coordinates infrastructure changes from intents in the Kubernetes API. Argo runs the workflow, which owns the tools, identities, and rules.

## Start here

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Wait for qualification and publication of the v0.7.0 packages.

1. **[Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — Create a ServiceAccount with OpenTofu in a test cluster you already have.
2. **[Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}})** — Create a disposable local cluster and the same ServiceAccount without an AWS account.
3. **[EKS sandbox]({{< relref "/docs/eks-labs" >}})** — Create a security group using Terraform and Pod Identity. Use a disposable AWS account. The scoped EC2 policy awaits EKS validation. Charges apply.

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

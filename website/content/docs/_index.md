---
title: Documentation
type: docs
weight: 1
---

IaC Stack coordinates infrastructure changes from intents in the Kubernetes API. Argo runs the workflow, which owns the tools, identities, and rules.

## Start here

[Understand IaC Stack]({{< relref "/docs/what-is-iacstack" >}}) and decide whether it fits. When you’re ready to try it:

**[Create your first stack on Kubernetes]({{< relref "/docs/getting-started" >}})**

[Evaluate the adoption requirements]({{< relref "/docs/tutorials/evaluating-adoption" >}}).

## Reference architectures

[Explore eight reference designs]({{< relref "/docs/reference-architectures" >}}): platform topologies, governed provisioning, Day 2, self-service and event-driven workflows.

## Operations and CLI

[Diagnose a stack]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) or see the [Helm lifecycle guide]({{< relref "/docs/operations/helm-lifecycle" >}}).

## Technical reference

[Read the API and contract]({{< relref "/docs/reference" >}}) before integrating a workflow or configuring access.

## Hands-on learning paths

- [Manual approval on EKS]({{< relref "/docs/eks-labs/manual-approval" >}}): learn the review-before-apply flow. Check the lab prerequisites and limitations.
- [Kind without AWS]({{< relref "/docs/getting-started/quickstart" >}}): prepare a local environment and explore the available scenarios.
- [Execution CLI]({{< relref "/docs/reference/execution-cli" >}}): inspect status, steps, logs and approvals.
- [On-demand executions]({{< relref "/docs/reference/run-requests" >}}) and [reconciliation triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): understand Day 2 operations.

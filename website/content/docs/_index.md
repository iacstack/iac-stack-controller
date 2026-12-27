---
title: Documentation
type: docs
weight: 1
---

IaC Stack coordinates infrastructure provisioning and operations from intents in the Kubernetes API. The workflow engine (Argo Workflows or Tekton Pipelines) runs the automation, retaining its own tools, identities and rules.

## Start here

**New to IaC Stack?** Start with the [six Quickstarts]({{< relref "/docs/getting-started" >}}). Choose Argo or Tekton and your environment: local Kind, existing Kubernetes or AWS EKS. You will install, register automation, declare a stack, approve a plan and verify the result.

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

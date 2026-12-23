---
title: Architecture
description: Understand intent, orchestration, execution, and state ownership.
weight: 23
---

The `IaCStack` is a persistent declaration in the Kubernetes API. IaC Stack Controller reconciles it and delegates each execution to a registered Argo WorkflowTemplate. The same cluster can use multiple workflow aliases with different pipelines and permissions.

![Architecture from Kubernetes intent through the controller, Argo Workflows and Terraform or OpenTofu]({{< site-asset "diagrams/architecture.svg" >}}?rev=2)

Solid arrows show intent and execution. Dashed arrows show the result returning through Argo and the controller updating the stack status. The Argo adapter is part of the controller, not a separately deployed service.

The diagram uses Terraform/OpenTofu as an execution example. A registered workflow may also use Ansible or custom scripts; the controller neither installs nor runs those tools. Drift intervals, cron and request-API calls enter the same reconciliation path.

## Separation of responsibilities

| Component | Responsibility |
| --- | --- |
| Kubernetes API and `IaCStack` | Store desired source revision, inputs, workflow alias, lifecycle policy, and status. GitOps can deliver the manifest. |
| IaC Stack Controller | Evaluate dependencies, suspension, retries and drift schedules. Coordinate an active execution, validate authorization and report status. |
| Execution contract and Argo adapter | Transport intent and correlate resolved source, target binding, progress, authorization and results with the correct attempt. |
| Argo Workflows | Orchestrate the selected WorkflowTemplate, its task Pods, outputs and approval gates. |
| Workflow and runner | Resolve source, target, identity, and backend. Validate, plan, apply governance, execute, and verify the result. |
| Terraform or OpenTofu and backend | Compute and apply the change. Maintain state and use the backend locking supported by the workflow. |

## From declaration to apply

1. The controller sees a change, a reconciliation request, or a scheduled drift check. It uses the alias, the name the stack uses to select its WorkflowTemplate.
2. The adapter hands the intent to Argo. The workflow reports the Git revision it actually resolved and the target and state it will operate on.
3. The workflow plans and evaluates policy or approval. If technical authorization is enabled, it asks the controller for permission and confirms it for that run just before apply. This does not replace human approval.
4. The workflow verifies the outcome. The controller records the result and evaluates the next lifecycle event.

[Technical authorization, grant, and claim details]({{< relref "/docs/reference/execution-contract" >}}).

The approved plan belongs to the workflow. Store it with restricted access, check its integrity and reject stale approval when an intent changes. One active attempt per stack is a controller guarantee. Protect backend state separately and assign one writer per state target.

## Deployment boundaries

Argo Workflows is installed in its own Helm release. Install the controller separately. A workflow may run in a dedicated namespace watched by Argo, using a ServiceAccount scoped to its target and state. The base controller image and a workflow runner image are distinct artifacts. The WorkflowTemplate decides which image each step uses.

[How it works]({{< relref "/docs/how-it-works" >}}) · [Operations]({{< relref "/docs/operations" >}}) · [Execution reference]({{< relref "/docs/reference/execution-contract" >}}) · [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

[Observability: metrics, process health and optional alerts]({{< relref "/docs/operations/observability" >}}).

## Reference architectures

[Explore eight reference designs]({{< relref "/docs/reference-architectures" >}}): platform topologies, governed provisioning, Day 2, self-service and event-driven workflows.

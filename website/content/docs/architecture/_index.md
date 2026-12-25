---
title: Architecture
description: Understand intent, orchestration, execution, and state ownership.
weight: 23
---

The `IaCStack` is a persistent declaration in the Kubernetes API. IaC Stack Controller reconciles it through a registered alias. The default adapter uses Argo Workflows. Version 0.6.0 also offers Tekton Pipelines as an experimental opt-in. The same cluster can use multiple workflow aliases with different pipelines and permissions.

![Architecture from Kubernetes intent through the controller, Argo Workflows and Terraform or OpenTofu]({{< site-asset "diagrams/architecture.svg" >}}?rev=2)

Solid arrows show intent and execution. Dashed arrows show the result returning through Argo and the controller updating the stack status. The Argo adapter is part of the controller, not a separately deployed service.

This diagram illustrates the default Argo deployment and uses Terraform/OpenTofu as an execution example. A registered workflow may also use Ansible or custom scripts; the controller neither installs nor runs those tools. Drift intervals, cron and request-API calls enter the same reconciliation path.

## Separation of responsibilities

| Component | Responsibility |
| --- | --- |
| Kubernetes API and `IaCStack` | Store desired source revision, inputs, workflow alias, lifecycle policy, and status. GitOps can deliver the manifest. |
| IaC Stack Controller | Evaluate dependencies, suspension, retries and drift schedules. Coordinate an active execution, validate authorization and report status. |
| Execution contract and engine adapter | Transport intent and correlate resolved source, target binding, progress, authorization and results with the correct attempt. |
| Argo Workflows | Orchestrate the selected WorkflowTemplate, its task Pods, outputs and approval gates. |
| Workflow and runner | Resolve source, target, identity, and backend. Validate, plan, apply governance, execute, and verify the result. |
| Terraform or OpenTofu and backend | Compute and apply the change. Maintain state and use the backend locking supported by the workflow. |

## Consumption, registry and evidence boundaries

A human, GitOps controller, Backstage portal or external event integration uses the Kubernetes API under its own permissions. The optional operator CLI does not run Terraform; the runner CLI provides execution evidence inside the workflow. The platform-owned alias registry is currently static Helm configuration, not a separate CRD. The engine orchestrates the runner, the IaC backend owns state and locking, and a separate artifact repository retains review files. Reviewers need authorized evidence access, not the runner's cloud identity.

A trigger identifies why a run started, `sequence` identifies the execution and `attempt` identifies technical retries. A read-only check capability is distinct from periodic reconciliation. Field observations in v0.6.0 demonstrate that editing the schedule can trigger GitOps and that an individual request can be followed by another base reconciliation. [Drift inspection]({{< relref "/docs/tutorials/drift-inspection" >}}) and [individual request inspection]({{< relref "/docs/tutorials/event-run-inspection" >}}) describe those limits. A dynamic catalog and separate scheduling/intent identity remain proposed changes.

## Engine selection in v0.6.0

An administrator binds the alias to an execution namespace, ServiceAccount and definition. In Argo the adapter submits a Workflow from a WorkflowTemplate. With Tekton it verifies a pinned Pipeline and observes the PipelineRun and its TaskRuns. For managed review a CustomRun waits for the same `IaCStackApproval` used by the controller. No runner Pod needs to wait. A storage helper may remain. A Tekton-only deployment can omit Argo. A mixed deployment needs the CRDs and permissions of both engines.

A continuous stack can monitor drift by interval or Cron. A calendar applies only to periodic repair and retries of that origin. Compatible integrations continue detection. Declarative changes, explicit requests, OnDemand and Destroy retain their own governance. A read-only dependency check may report a difference without starting an Apply.

[Controls and migration]({{< relref "/docs/reference/qualification-v060" >}}) · [Requests and evidence]({{< relref "/docs/reference/iacstack-api" >}})

## From declaration to apply with Argo

1. The controller sees a change, a reconciliation request, or a scheduled drift check. It uses the alias, the name the stack uses to select its WorkflowTemplate.
2. The adapter hands the intent to Argo. The workflow reports the Git revision it actually resolved and the target and state it will operate on.
3. The workflow plans and evaluates policy or approval. If technical authorization is enabled, it asks the controller for permission and confirms it for that run just before apply. This does not replace human approval.
4. The workflow verifies the outcome. The controller records the result and evaluates the next lifecycle event.

[Technical authorization, grant, and claim details]({{< relref "/docs/reference/execution-contract" >}}).

The approved plan belongs to the workflow. Store it with restricted access, check its integrity and reject stale approval when an intent changes. One active attempt per stack is a controller guarantee. Protect backend state separately and assign one writer per state target.

## Existing infrastructure

Confirm which writer owns the resources and backend key. Record lineage, check a read-only plan and stop the previous writer before enabling a mutating attempt. Preserve state and review the live result. Portals and automation use the same API and require their own RBAC.

## Deployment boundaries

In the default profile, Argo Workflows is installed in its own Helm release. Install the controller separately. A workflow may run in a dedicated namespace watched by Argo, using a ServiceAccount scoped to its target and state. The base controller image and a workflow runner image are distinct artifacts. The WorkflowTemplate decides which image each step uses.

[How it works]({{< relref "/docs/how-it-works" >}}) · [Operations]({{< relref "/docs/operations" >}}) · [Execution reference]({{< relref "/docs/reference/execution-contract" >}}) · [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

[Observability: metrics, process health and optional alerts]({{< relref "/docs/operations/observability" >}}).

## Reference architectures

[Explore eight reference designs]({{< relref "/docs/reference-architectures" >}}): platform topologies, governed provisioning, Day 2, self-service and event-driven workflows.

## Execution boundaries

GitOps, scheduled drift and individual run requests are distinct triggers. A trigger is not authorization. Human approval, policy evaluation and the technical claim are separate controls. The current Helm alias registry is installation configuration: replacing its list can remove existing aliases. A dynamic registry and separate operational/intent identities are proposed changes, not current capabilities.

```text
GitOps / DriftCheck / RunRequest
              |
       IaC Stack Controller
              |
       Registered workflow
              |
       Plan -> Governance -> Claim -> Apply -> Verify
              |
       Result -> Stack / Request status
```

This is a conceptual flow for a mutating, authorization-enabled workflow; no-change and rejected plans do not need an apply.

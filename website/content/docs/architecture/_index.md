---
title: Architecture
description: Understand intent, orchestration, execution, and state ownership.
weight: 23
---

An `IaCStack` declares intent in the Kubernetes API. Version 0.8.5 supports a static alias or a named definition in a platform-authorized profile. Argo Workflows is the default. Tekton Pipelines is a supported alternative selected explicitly.

{{< architecture-diagram >}}

Follow the solid arrows from the stack to the runner. Choose one engine per execution. Dashed arrows trace the result back to the stack. Both adapters are part of the controller.

The runner in this example uses Terraform or OpenTofu. Other workflows can use Ansible or scripts. [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) control different parts of the lifecycle.

## Where does Composition fit?

The diagram follows one Stack. With **Composition** enabled, the flow starts one step earlier:

1. The platform publishes an offering and pins its template version and digest. The squad submits an `IaCStackComposition` with the reference and parameters.
2. In the same Controller, the Composition reconciler stages the children and checks their identities. Each `IaCStack` follows the flow in the diagram with its own dependencies and approval rules.
3. The parent aggregates results. Read `status.children` to find the affected child and `status.nextAction` to see who acts next. The parent does not run a second apply.

Composition is optional and uses a [separate alpha CRD](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/charts/iacstack-controller/optional/iacstackcomposition.yaml). [Follow the flow on Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

## Separation of responsibilities

| Component | Responsibility |
| --- | --- |
| Kubernetes API and `IaCStack` | Store desired source revision, JSON inputs, workflow reference, lifecycle policy, and status. GitOps can deliver the manifest. |
| IaC Stack Controller | Evaluate dependencies, suspension, retries and drift schedules. Coordinate an active execution, validate authorization and report status. |
| Execution contract and engine adapter | Transport intent and correlate resolved source, target binding, progress, authorization and results with the correct attempt. |
| Argo Workflows | Orchestrate the selected WorkflowTemplate, its task Pods, outputs and approval gates. |
| Tekton Pipelines | Orchestrate the PipelineRun, TaskRuns and approval CustomRun when required. |
| Workflow and runner | Resolve source, target, identity, and backend. Validate, plan, apply governance, execute, and verify the result. |
| Terraform or OpenTofu and backend | Compute and apply the change. Maintain state and use the backend locking supported by the workflow. |

## Consumption, registry and evidence boundaries

A person, GitOps controller, portal or integration uses the API with its own permissions. The operator CLI reads Kubernetes. The runner CLI provides evidence inside the workflow. The backend owns state and locking. Review text can live in the Workflow, a private repository or an immutable Secret. Limit readers and keep the saved plan separate.

The platform sets engine, execution namespace and ServiceAccount in the [authorized profile]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}). A static alias takes precedence even when invalid. Trusted authors publish definitions. Admission controls which definitions a caller may select and permitted images, sources and inputs. A visible name grants no permission.

`trigger` identifies the cause, `sequence` the reservation and `attempt` the technical attempt. In v0.8.5 an interval or retry edit alone can preserve the reviewed execution. A new input or source requires fresh evaluation. An individual no-op can preserve previously proven convergence. An uncertain write blocks automatic replay. See [drift]({{< relref "/docs/tutorials/manual-drift" >}}) and [individual operations]({{< relref "/docs/tutorials/manual-run-request" >}}).

## Engine selection

In v0.8.5, [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) identify evidence within a graph authored by the platform. In Argo the adapter submits a Workflow from a WorkflowTemplate. With Tekton it verifies a pinned Pipeline and observes the PipelineRun and its TaskRuns. For managed review a CustomRun waits for the same `IaCStackApproval` used by the controller. No runner Pod needs to wait. A storage helper may remain. A Tekton-only deployment can omit Argo. A mixed deployment needs the CRDs and permissions of both engines.

A continuous stack can monitor drift by interval or Cron. A calendar applies only to periodic repair and retries of that origin. Compatible integrations continue detection. Declarative changes, explicit requests, OnDemand and Destroy retain their own governance. A read-only dependency check may report a difference without starting an Apply.

[Checks and retries]({{< relref "/docs/reference/qualification-v060" >}}) · [Requests and evidence]({{< relref "/docs/reference/iacstack-api" >}})

## From declaration to apply with Argo

1. The controller sees a change, a reconciliation request, or a scheduled drift check. It resolves the WorkflowTemplate name through the authorized profile or alias.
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

GitOps, periodic drift and individual requests are distinct triggers. Policy and human review precede technical authorization when required. `ReadOnly` needs a separate integration and cannot start apply on check failure. Editing a timer cannot transfer approval to a different attempt.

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

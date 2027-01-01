# Architecture

IaC Stack Controller reconciles an infrastructure declaration through the Kubernetes API. The declaration can outlive many runs. An attempt captures one intent, uses a registered integration and leaves evidence about what happened. The workflow verifies the target. The controller decides whether that evidence still belongs to the current intent.

## Optional coordination in v0.9.0

The manager can reconcile an [alpha composition](platform-090-en.md) into ordinary namespaced stacks. The parent pins an approved package, reserves logical IDs, stages suspended children and verifies the recorded UIDs before release. Only each stack's existing reconciler coordinates attempts. Approval, claim, state locking and verification stay with their existing authorities. A portal or GitOps synchronizer submits intent through the one channel authorized for its destination.

For [selective impact](adr/0036-selective-output-impact.md), the controller compares verified public maps from one producer scope. It can request a read-only Check on a direct consumer. The runner still owns execution and state. The [current evidence model](adr/0038-reconciliation-state-and-external-observation.md) leaves durable reconciliation facts in Kubernetes and any long-term observation store outside the controller.

## Reading the result in v0.9.1

The reconciler writes a [read-only summary](operational-status-v0.9.1.md) for each Stack. A human decision is distinct from its delivery to the engine, authorization to write and the verified effect. A Composition aggregates current observations: a child with drift can surface as `DriftDetected` on the parent. A higher-priority wait or failure can take precedence. Inspect the child before acting. [Try two Stacks on Kind](https://iacstack.io/docs/getting-started/composition-kind/).

## Responsibilities and trust

| Boundary | Owner and responsibility |
| --- | --- |
| Desired state | The stack owner declares source, inputs, dependencies, reconciliation mode and lifecycle in `IaCStack`. Kubernetes stores the object and enforces API access. A GitOps system is one possible writer. |
| Coordination | The controller evaluates readiness, suspension, schedules, deletion, retry and exclusivity per stack. It reserves attempts, validates evidence, handles technical authorization and projects status. |
| Registration | The platform team defines engine placement, ServiceAccount and contract capabilities. A stack selects a native name or a registered alias. Protect the registration, templates, pipeline definitions, runner images and write access to native resources. |
| Orchestration | An adapter translates the execution contract. Argo Workflows is the default. The Tekton adapter requires explicit configuration. The chosen engine schedules work and records native progress. |
| Execution | A trusted workflow resolves the actual revision, verifies identity, target and backend, plans, evaluates policy, obtains required decisions, applies the exact authorized change and checks the outcome. |
| State | Terraform and OpenTofu are reference tools. The configured backend holds state and its locking mechanism. Its owner manages access, versions, backups and recovery. |
| Consumption | The optional kubectl plugin, portals and automation read the API under their own RBAC. Separate roles can submit requests or decisions. A client never needs to patch controller status to request work. |

A reservation protects one stack. Two stacks can still address the same state key. Assign a single writer to each target, use backend locking and keep plans, credentials and state private. Platform registration is a trust boundary. A controller cannot prevent an arbitrary privileged script from writing directly to a provider.

## Current registration and lifecycle limits

In v0.8.5, use [native references](adr/0017-native-workflow-references.md) for a new installation or keep the static catalog. The profile maps a stack namespace to one execution scope. A stack selects a template by name. Restrict writes to native definitions and configure admission for tenant policy before accepting untrusted inputs. [Native JSON inputs](adr/0018-native-json-inputs.md) retain their types through both adapters. The controller validates representation and replacement constraints. The trusted workflow validates tool variables and target permissions.

```mermaid
flowchart LR
  U[Stack owner or GitOps] --> A[Admission and RBAC] --> S[IaCStack]
  T[Trusted publisher] --> D[WorkflowTemplate or Pipeline]
  S --> C[Reconcile and reserve]
  D --> I[Authorized integration and identity]
  I --> C
  C --> R[Workflow or PipelineRun]
  R --> P[Plan and policy evidence]
  P -->|RequireApproval| H[Bound IaCStackApproval]
  H --> G[Technical grant and claim]
  P -->|Allow| G
  P -->|Deny or NoChanges| O[Observe outcome]
  G --> V[Apply and verify] --> O
  V --> B[Backend state and lock]
  C --> Q[Isolated check] --> O
```

[Publication controls](adr/0020-authorized-execution-profiles.md) apply independently of stack permissions. On a collision, even an unavailable static alias blocks native lookup. A trusted publisher controls the graph. [Tekton roles](design/rfc-010-tekton-task-roles.md) identify evidence producers without imposing task order. The claim binds an attempt to a PipelineRun. It cannot identify which privileged helper invoked the API.

[Execution identity](adr/0016-execution-intent-separation.md) separates base convergence, effective inputs, scheduling controls and the reserved attempt. A schedule edit alone preserves an existing plan. A periodic check in ReadOnly mode requires a separate check profile. A request without changes can preserve an already verified base. A possible partial write requires evidence before recovery.

## From intent to a verified outcome

1. Evaluate the current UID and generation, revision, mode, dependencies and lifecycle. A replacement with the same name is a different object. A daily schedule, a declarative edit and an individual request have different origins.
2. Reserve one attempt and bind it to the selected integration and native execution UID. Observe that execution across reconciles and leader changes. Keep old decisions and receipts bound to their original identities.
3. The workflow resolves its source and state binding and computes a plan. It can report no changes, deny the change, or require a human decision. Managed review binds one `IaCStackApproval` to a particular stack, execution, node and plan. When enabled, review integrity also covers the exact sanitized preview.
4. For a governed mutation the integration requests technical authorization. The controller rechecks the current intent and applicable policies. The runner must successfully claim a valid grant before writing. Approval alone grants no right to mutate. A later window closure does not revoke an effective claim.
5. The workflow executes and verifies. The controller checks the identity and result and records conditions. A missing execution or an uncertain write requires investigation. Preserve evidence and inspect the live target and state before deciding on recovery.

## Scheduling and dependency boundaries

- Continuous reconciliation reacts to declared changes. Optional interval or Cron checks detect drift. The remediation calendar limits the start of periodic repair, including retries of that origin. Detection can continue with a compatible integration. A deny overrides an allow. Creation, declarative edits, explicit reconciliation, OnDemand and Destroy follow their own controls.
- OnDemand uses individual immutable `IaCStackRunRequest` objects. Only permitted runtime overrides belong to that attempt. The continuous reconciliation request remains a coalescing slot. A retry identifies a failed attempt and retains its origin and inputs.
- `dependsOn` coordinates readiness in the same namespace. Impact traversal reports possible consumers. A verified change of published output evidence may trigger an opted-in, read-only check of a direct dependent. A diagnostic grants no permission to apply. The controller does not parse infrastructure code to infer impact.
- Deleting a stack follows its lifecycle policy. Retain can leave resources and state behind. Destroy requires compatible execution and verification. Inspect a blocked finalizer before intervening.

## Integrations

Argo maps an alias to a WorkflowTemplate and observes a Workflow. Tekton binds a pinned Pipeline specification to a PipelineRun, checks intermediate TaskRun results and handles a managed review through a CustomRun. No runner Pod waits for the human. Storage helpers can still exist. Each installation requires the engines, CRDs, watches and permissions selected by its registrations. Mixed installations need both. Neither adapter implements a second policy engine.

![Argo Workflows or Tekton Pipelines with a Terraform or OpenTofu runner](diagrams/architecture.svg)

The diagram shows the default deployment. [Implementation architecture](implementation-architecture.md) traces both paths. [API reference](api-reference.md) and [execution contract](iacstack-execution-contract.md) describe the public interfaces.

## Brownfield adoption and non-goals

Inventory the current owner, revision, identity, backend key or workspace, state lineage and locking. Check the existing resources against a non-mutating plan. Quiesce the previous writer, preserve the backend and verify the first controlled attempt before enabling automatic repair. Do not infer ownership from a matching stack name.

The project provides declarative lifecycle management. It does not provide an IaC language, a workflow builder, a policy evaluator, a credential broker, a portal or a state store. Tool support depends on a validated integration. Status and metrics describe observations. Historical inspection depends on retention of native runs, decisions, logs and artifacts.

[Concepts](concepts.md) · [Workflow walkthroughs](workflow-examples.md) · [Execution CLI](iacstack-execution-cli.md)

## Manual approval in v0.8.5

The Argo and Tekton quickstarts use the Kubernetes approval API. A registered Argo workflow checks out a pinned root, runs OpenTofu or Terraform, and publishes bounded review text. Workflow readers can read that text. The CLI verifies its digest. An immutable decision covers a specific plan and workflow. Only a technical grant and a successful claim permit applying the private saved plan.

In the Argo PVC guides, the workflow owns its local backend. A dedicated PVC stores one stack's state under namespace, name and UID. An owner marker and volume identifier guard accidental reuse. The temporary workspace holds the checkout and saved plan and can be removed on workflow completion. A PVC is no backup and ReadWriteOnce does not serialize writers on one node. Keep native locking enabled and restrict who can schedule pods or mount these volumes. Use the S3 tutorial separately for remote state. Never point the PVC tutorial at an existing remote deployment.

[Attempt identity](adr/0016-execution-intent-separation.md) describes the operational edit boundary. The [registry proposal](adr/0015-opt-in-workflow-registry.md) was superseded by [native references](adr/0017-native-workflow-references.md). A static Helm values update must include all aliases.

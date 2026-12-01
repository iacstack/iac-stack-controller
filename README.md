# IaC Stack Controller

<div align="center">

## Adopt. Don't rebuild.

Bring your existing infrastructure, IaC code, and automation into a Kubernetes-native lifecycle management model — with minimal changes.

| ♻️ Reuse | ⚙️ Customize | 🔄 Reconcile |
| :---: | :---: | :---: |
| Existing infrastructure and automation | Your workflows, your rules | Declarative lifecycle management |

</div>

> **Project status: early development.** This repository establishes the project's identity and product direction. The initial implementation is being developed and validated in a Platform Engineering proof of concept; the standalone controller, installation artifacts, and releases are not yet available here. The project is intended to become open source; its license is still to be defined.

## What is IaC Stack Controller?

IaC Stack Controller is a Kubernetes-native controller designed to manage the lifecycle of Infrastructure as Code (IaC) stacks declaratively through customizable execution workflows.

It decouples infrastructure reconciliation from execution, allowing organizations to reuse their existing infrastructure, IaC code, automation, and governance processes while adopting a declarative management model.

The controller manages **when to execute, under which conditions, and how to track the lifecycle**. The workflow defines **how to execute**.

The controller uses Argo Workflows as its workflow engine. Its reference workflows use Terraform and OpenTofu.

## Core pillars

### ♻️ Seamless Adoption

**Adopt without rebuilding.**

Reuse existing infrastructure, IaC modules, configurations, state, policies, and automation while minimizing the changes required to adopt declarative lifecycle management.

The project is designed for organizations with established infrastructure automation as well as teams starting from scratch. The goal is to preserve existing investments rather than require a wholesale redesign of infrastructure or operational processes.

### ⚙️ Workflow Freedom

**Your workflows, your rules.**

Define your own execution workflows, tools, stages, policies, approvals, and operational processes without modifying the controller.

The execution contract standardizes communication and lifecycle semantics, not the internal structure of the workflow. Organizations can retain their own governance and choose execution strategies that fit their technical, operational, and regulatory requirements.

### 🔄 Declarative Lifecycle

**Beyond execution. Continuous reconciliation.**

Manage infrastructure through a declarative Kubernetes API, with lifecycle management, dependencies, concurrency control, drift-check scheduling, retries, authorization, and observability.

Infrastructure intent persists independently of individual workflow executions, allowing the controller to coordinate reconciliation over time.

## How it works

Declare an infrastructure stack, select an execution workflow, and let the controller coordinate its lifecycle.

### 1. Declare an infrastructure stack

The following example describes an EKS stack that uses an existing IaC repository, a governed execution workflow, and a network dependency.

> **API baseline (`v1alpha1`).** The POC implements `inputs` and `lifecycle.deletionPolicy`. The example requires a configured workflow and source. Ownership of the `iacstack.io` domain remains to be verified before publication.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: eks-production

spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/eks
    version: v1.0.0

  workflowRef:
    name: governed

  inputs:
    entity: br
    environment: prod
    region: us-east-1

  dependsOn:
    - name: network-production

  suspend: false

  reconciliation:
    driftCheckInterval: 24h
    retryPolicy:
      strategy: ExponentialBackoff
      interval: 30s
      maxInterval: 10m
      maxRetries: 3

  lifecycle:
    destroy: false
    deletionPolicy: Retain
```

| Field | Purpose |
| --- | --- |
| `sourceRef` | Identifies the existing IaC source, path, and revision. The workflow resolves and pins the effective revision. |
| `workflowRef` | Selects a registered execution integration by alias. If omitted, the configured default is used. |
| `inputs` | Supplies user-defined data to the execution workflow without imposing tool-specific semantics. The current format is a map of string values. |
| `dependsOn` | Declares prerequisite stacks in the same namespace. |
| `suspend` | Controls whether new reconciliation attempts may be scheduled. |
| `reconciliation` | Configures periodic drift checks and retry behavior. |
| `lifecycle` | Expresses explicit destruction intent and the policy for deleting the stack resource. |

The `deletionPolicy` field uses `Retain` as the safe default and `Destroy` to request governed teardown upon deletion. Setting `destroy: true` expresses explicit destruction intent while the stack resource still exists. Neither setting bypasses workflow governance or grants implicit authorization to modify infrastructure.

### 2. Reuse your existing configuration model

The controller passes the declared inputs to the execution workflow. It does not interpret them as Terraform variables or enforce a specific infrastructure configuration model.

For teams using centralized configuration, the workflow can use identifiers such as `entity` and `environment` to resolve the appropriate configuration files, backend, and target.

For teams using traditional IaC inputs, a compatible workflow can instead map the supplied values directly to the module's variables.

```yaml
# Alternative inputs for a workflow that maps them to module variables.
inputs:
  instance_type: t3.medium
  instance_count: "3"
  enable_monitoring: "true"
```

The workflow is responsible for validation and any conversion to the types expected by the IaC tool. Credentials and sensitive values should be obtained through authorized secret mechanisms, not embedded in the stack inputs.

### 3. Execute the selected workflow

The controller observes the stack, evaluates dependencies and reconciliation requirements, and starts the registered `governed` integration through the Argo Workflows adapter.

In this example, the organization has configured a Terraform workflow with policy-driven decisions, conditional human approval, and the controller's authorization handshake enabled.

![Governed workflow showing controller authorization, OPA decisions, human approval, and the NoChanges, Blocked, and Verified results](docs/diagrams/execute-selected-workflow.svg)

*This example shows the successful and governance-blocked paths with authorization enabled and a successful claim. The execution contract and controller also handle operational failures, cancellation, stale intents, and authorization conflicts.*

The workflow publishes its resolved source and target binding before reporting progress, requesting authorization, or reporting success. Policy evaluation and human approval determine whether a change is acceptable; controller authorization separately confirms that the execution is still associated with the current valid intent. An automatic policy decision does not bypass the authorization handshake.

The organization can replace OPA, add scanners, cost analysis, or tests, or choose a different approval strategy without modifying the controller.

### 4. Continue managing the lifecycle

The workflow reports its outcome through the execution contract. The controller updates the resource status and conditions and continues observing the declared intent.

| Event | Expected behavior |
| --- | --- |
| Source revision or inputs change | Evaluate the updated intent and coordinate a new execution safely. |
| Dependency is not ready | Wait until the dependency requirements are satisfied. |
| Drift-check interval elapses | Schedule a drift check through the selected workflow; remediation follows that workflow's governance. |
| Retryable execution failure | Apply the configured retry strategy when eligible. |
| Explicit destroy intent | Coordinate destruction through the selected workflow and its governance controls. |
| Stack deletion with `Retain` | Remove the stack resource without destroying its managed infrastructure. |
| Stack deletion with `Destroy` | Request governed teardown before finalizing deletion. |

Only one execution may be active per stack. State locking and protection against multiple stacks managing the same infrastructure remain responsibilities of the workflow and its backend.

**One declarative API. Your existing IaC. Your own workflows. Continuous lifecycle management.**

## The problem

Organizations often already have years of investment in Infrastructure as Code: reusable modules, established remote backends, CI pipelines, approval processes, security policies, and production infrastructure.

Moving toward Platform Engineering and declarative infrastructure management can introduce new requirements:

- Continuous reconciliation and drift management.
- Consistent lifecycle, dependency, and concurrency controls.
- Different governance requirements across stacks and environments.
- Reusable infrastructure APIs and self-service capabilities.
- Integration of existing automation without unnecessary rewrites.

IaC Stack Controller aims to address these requirements by providing a common lifecycle management layer while preserving the freedom to implement execution workflows.

**Evolve your infrastructure management model without rebuilding your infrastructure automation.**

## Seamless Adoption

An organization running Terraform through GitHub Actions can retain its existing modules, configurations, backend, and much of its execution logic while adapting the workflow to Argo Workflows and the controller's execution contract.

### Before and after

![Before and after adoption showing how existing IaC and automation are reused with IaCStack, the controller, and Argo Workflows](docs/diagrams/seamless-adoption.svg)

### Preserve existing investments

| Existing component | Adoption approach |
| --- | --- |
| Provisioned infrastructure | Preserve resources |
| Terraform / OpenTofu modules | Reuse code |
| Configuration and variables | Reuse configuration |
| Existing state and backend | Preserve, after validating state ownership, binding, and locking |
| Automation scripts | Reuse or adapt |
| Security policies and scanners | Reuse or integrate |
| Approval processes | Preserve or evolve |
| Execution pipelines | Adapt to the supported workflow engine and execution contract |
| Lifecycle coordination | Delegate to the controller |

Well-modularized automation may require only small changes to its execution logic. The amount of work depends on how the original pipeline handles credentials, state, artifacts, approvals, and execution.

Adoption is not an automatic conversion of GitHub Actions pipelines. A safe migration must preserve state and resource ownership, validate the target and execution identity, and prevent the old and new automation from modifying the same infrastructure concurrently. Avoiding resource recreation and minimizing migration changes are design goals that must be verified in brownfield adoption scenarios.

## Workflow Freedom

### One controller. Multiple workflows.

Different stacks can require different operational processes, even within the same organization.

| Execution strategy | Example workflow |
| --- | --- |
| Direct execution | Prepare → Plan → Apply → Verify |
| Manual approval | Prepare → Plan → Approval → Apply → Verify |
| Policy-driven execution | Prepare → Plan → Policy evaluation → Decision → Apply → Verify |
| Enterprise governance | Prepare → Plan → Scan → Cost analysis → Policy evaluation → Approval → Apply → Test |
| Custom execution | Organization-defined steps → Contract-compliant result |

These are illustrative workflow designs, not mandatory pipeline stages. Each workflow must comply with its configured execution contract.

Organizations can register multiple approved workflow integrations and select the appropriate integration for a stack. Policy engines such as OPA, security scanners, approval mechanisms, programming languages, and execution tools belong to the workflow implementation rather than the controller core.

The authorization handshake is enabled by default in the current implementation and can be disabled for a trusted integration whose execution contract allows it. Human approval and policy decisions remain independent responsibilities of the workflow. Operators must protect workflow templates, identities, and outputs and restrict access to integrations according to their governance requirements.

## Declarative Lifecycle

The controller is designed to provide a consistent infrastructure lifecycle management layer across compatible workflows.

| Capability | Responsibility |
| --- | --- |
| Reconciliation | Observe desired infrastructure intent and coordinate execution |
| Lifecycle management | Coordinate creation, updates, destruction, and retention |
| Dependencies | Evaluate dependencies between stacks |
| Concurrency | Maintain at most one active execution per stack |
| Drift management | Schedule drift checks and track workflow-reported drift |
| Retry management | Coordinate retries according to reconciliation policy |
| Authorization | Provide a configurable authorization handshake |
| Observability | Expose Kubernetes status, conditions, events, structured logs, and metrics |

The controller coordinates drift checks; detection and remediation are performed by the compatible workflow. Execution exclusivity is scoped to a stack resource and does not replace backend locking or protection against multiple stacks targeting the same state.

## Architecture

![Architecture showing IaCStack, the controller, the execution contract, and Argo Workflows orchestrating Terraform or OpenTofu](docs/diagrams/architecture.svg)


### Separation of responsibilities

| Component | Responsibility |
| --- | --- |
| IaCStack | Represent declarative infrastructure intent |
| Controller | Manage reconciliation, lifecycle, dependencies, concurrency, and authorization |
| Execution contract | Standardize intent, resolved source and binding, progress, authorization, and result |
| Execution adapter | Translate the execution contract to the supported workflow engine |
| Workflow engine | Orchestrate the execution |
| Custom workflow | Implement execution logic, governance, identity, state handling, and verification |
| IaC tool | Manage infrastructure resources |

A workflow must report its result and resolved source according to the contract. It remains responsible for validating the target, protecting state, enforcing its governance policies, and verifying the outcome. The controller does not interpret tool-specific commands or internal workflow stages.

### Architectural principles

| Principle | Meaning |
| --- | --- |
| Kubernetes Native | Build on Kubernetes APIs, CRDs, reconciliation, status, events, and RBAC |
| Tool Agnostic Core | Keep tool-specific execution logic outside the controller |
| GitOps Agnostic | Do not require a specific GitOps implementation; Kubernetes API clients can submit intent |
| Extensible Execution Architecture | Isolate execution-engine integration behind adapters |
| Contract-Driven Integration | Standardize communication without prescribing the internal workflow |
| Governance by Design | Provide coordination and authorization mechanisms without mandating a specific policy engine |
| Separation of Concerns | Separate lifecycle management, orchestration, and infrastructure execution |
| Composable Architecture | Leverage existing ecosystem components |
| Observable by Design | Expose operational signals independently of workflow internals |

## Integrations

### Workflow engine

Argo Workflows orchestrates execution. The controller submits intent through its Argo adapter and reads back workflow progress and results. Teams can submit stack intent through any Kubernetes API client, including GitOps tools such as Argo CD and Flux.

### Infrastructure tools

| Tool | Status |
| --- | --- |
| Terraform | Initial reference workflow |
| OpenTofu | Initial reference workflow |
| Pulumi | Potential integration |

The controller's execution contract is independent of the IaC tool. Additional tools require compatible workflows and validation of their lifecycle, identity, state, and verification semantics before they can be considered supported integrations.

## Who is it for?

- **Platform Engineering teams** building internal platforms, infrastructure APIs, Golden Paths, and self-service capabilities.
- **Cloud and infrastructure teams** evolving established IaC automation toward declarative management.
- **DevOps and SRE teams** looking for continuous reconciliation, consistent lifecycle controls, and execution flexibility.
- **Enterprise and regulated environments** requiring custom approval, security, compliance, audit, and segregation processes.

## Progressive adoption

Organizations can introduce declarative lifecycle management at their own pace.

| Stage | Goal |
| --- | --- |
| Preserve | Reuse existing infrastructure, state, modules, scripts, and operational processes |
| Govern | Preserve or customize policy evaluation, scans, and approval requirements |
| Automate | Enable controlled automatic execution where appropriate |
| Reconcile | Introduce periodic drift checks and governed remediation |
| Enable | Integrate with platform APIs, IDPs, and self-service Golden Paths |

These stages illustrate a possible adoption journey, not a mandatory maturity model. Teams may select the capabilities that fit their requirements without replacing the controller.

## Non-goals

IaC Stack Controller is not intended to be:

- A new Infrastructure as Code language or a replacement for Terraform or OpenTofu.
- A CI/CD or workflow engine, or a replacement for Argo Workflows.
- An Internal Developer Portal.
- A policy engine.
- A complete infrastructure automation platform.
- A proprietary infrastructure state manager.

Its focus is declarative infrastructure lifecycle management while preserving freedom of execution.

## Mission, vision, and value proposition

**Mission:** Simplify the adoption of declarative infrastructure management while preserving existing investments and allowing organizations to define their own execution and governance processes.

**Vision:** Become an extensible Kubernetes-native infrastructure lifecycle management layer, independent of specific IaC tools with flexible workflow execution through Argo Workflows.

**Value proposition:** Enable organizations to evolve their infrastructure and Platform Engineering practices without unnecessarily rebuilding existing automation or sacrificing operational freedom.

## Project status and roadmap direction

The standalone repository is being prepared. The current implementation originates in a Platform Engineering proof of concept. Before an initial public release, the project aims to:

- Extract and consolidate the controller, API, and execution contract.
- Establish standalone installation, documentation, and reference workflows.
- Validate brownfield adoption with existing infrastructure and state.
- Validate end-to-end reconciliation, governance, failure recovery, and operational behavior.
- Establish release, contribution, security, and licensing practices.

Additional IaC tools require compatible workflows and separate validation.

The implemented Kubernetes resource kind is `IaCStack`, with an initial `v1alpha1` API. The final API group is pending domain verification. Installation instructions, compatibility guarantees, and the license will be published once established.

---

<div align="center">

**Adopt. Don't rebuild.**

Reuse what you have.  
Customize what you need.  
Reconcile continuously.

**Reuse. Customize. Reconcile.**

</div>

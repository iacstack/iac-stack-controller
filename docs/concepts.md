# Concepts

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

## Seamless Adoption

An organization running Terraform through GitHub Actions can retain its existing modules, configurations, backend, and much of its execution logic while adapting the workflow to Argo Workflows and the controller's execution contract.

### Before and after

![Before and after adoption showing how existing IaC and automation are reused with IaCStack, the controller, and Argo Workflows](diagrams/seamless-adoption.svg)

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

## Lifecycle and drift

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

## Mission, vision, and value proposition

**Mission:** Simplify the adoption of declarative infrastructure management while preserving existing investments and allowing organizations to define their own execution and governance processes.

**Vision:** Become an extensible Kubernetes-native infrastructure lifecycle management layer, independent of specific IaC tools with flexible workflow execution through Argo Workflows.

**Value proposition:** Enable organizations to evolve their infrastructure and Platform Engineering practices without unnecessarily rebuilding existing automation or sacrificing operational freedom.

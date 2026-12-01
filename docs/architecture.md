# Architecture

![Architecture showing IaCStack, the controller, the execution contract, and Argo Workflows orchestrating Terraform or OpenTofu](diagrams/architecture.svg)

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

## Non-goals

IaC Stack Controller is not intended to be:

- A new Infrastructure as Code language or a replacement for Terraform or OpenTofu.
- A CI/CD or workflow engine, or a replacement for Argo Workflows.
- An Internal Developer Portal.
- A policy engine.
- A complete infrastructure automation platform.
- A proprietary infrastructure state manager.

Its focus is declarative infrastructure lifecycle management while preserving freedom of execution.

[Concepts](concepts.md) · [Workflow walkthroughs](workflow-examples.md) · [Execution CLI design](design/execution-cli.md)

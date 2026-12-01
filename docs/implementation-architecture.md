# Implementation architecture

An `IaCStack` declares infrastructure intent in the Kubernetes API. The controller manages the intent and its lifecycle. Argo Workflows orchestrates each attempt. The workflow owns infrastructure execution and verification.

![IaC Stack execution responsibilities](iacstack-execution-responsibilities.svg)

| Component | Responsibility |
| --- | --- |
| IaC Stack Controller | Evaluates dependencies, desired intent, drift schedules, retries, and deletion policy. Coordinates at most one active execution per stack. |
| Execution contract and Argo adapter | Submit intent and exchange resolved source, progress, authorization, and result with a registered WorkflowTemplate. |
| Workflow | Resolves and validates the source, target, identity, and state binding. Implements plan, policy, approval, apply, and verification as needed. |
| IaC engine and backend | Compute and apply changes. The backend provides the state and locking configured by the workflow. |

## Adoption and governance

**Seamless Adoption.** Reuse existing modules, scripts, and state after validating backend binding and ownership. Transition write access from the previous automation before enabling the new workflow. The Kind suite includes a brownfield scenario that creates state externally, adopts it, and checks that the resource identity is preserved.

**Workflow Freedom.** Register multiple integrations and let a stack select a configured alias. Policy evaluation and human approval belong to the workflow. Controller authorization checks whether the attempt still corresponds to the current eligible intent. The optional execution CLI implements the workflow side of that handshake.

**Declarative Lifecycle.** Reconciliation schedules attempts and drift checks and records outcomes. Compatible workflows detect drift and determine remediation under their configured governance. Prefer a backend with locking and define ownership for each state target.

[Execution contract](iacstack-execution-contract.md) · [CLI](iacstack-execution-cli.md) · [Operating the controller](operations.md)

# IaC Stack Controller

**Adopt. Don't rebuild.**

IaC Stack Controller brings existing infrastructure automation into a declarative Kubernetes lifecycle. Declare a stack, select a workflow, and let Kubernetes track the infrastructure intent and its execution.

| Core pillar | What it gives you |
| --- | --- |
| **Seamless Adoption** · Adopt without rebuilding | Reuse existing IaC modules, infrastructure, state, and automation. Validate state ownership and locking before transferring control of an existing stack. |
| **Workflow Freedom** · Your workflows, your rules | Choose your runner, execution stages, approvals, and policy. Register a compatible Argo WorkflowTemplate and select it per stack with `workflowRef.name`. |
| **Declarative Lifecycle** · Continuous reconciliation | Manage dependencies, retries, drift checks, retention, and destruction through the Kubernetes API. Inspect progress through status, conditions, events, logs, and metrics. |

**Status:** early development. This repository contains the standalone source and development installation. Published release artifacts and licensing are pending. Argo Workflows is the implemented execution integration. The reference test workflows exercise Terraform and OpenTofu.

## Get started

- [Try a stack in Kind](docs/getting-started.md#try-a-stack-in-kind) using the local developer smoke test.
- [Install into a development cluster with Argo Workflows](docs/getting-started.md#use-an-existing-argo-workflows-installation).
- [Register your own workflow](docs/getting-started.md#register-a-workflow) and see the [execution contract](docs/iacstack-execution-contract.md).
- [Run the full test suite](tests/README.md).

## How it works

The controller reconciles `IaCStack` resources, evaluates dependencies, manages execution eligibility and authorization, and tracks results. Argo Workflows orchestrates the chosen execution. The workflow resolves the source and target, operates the infrastructure, and reports the outcome. That separation lets an existing workflow keep its own execution logic and governance.

[Architecture and responsibilities](docs/architecture.md) · [Operations](docs/operations.md) · [Roadmap](docs/planned-evolutions.md)

## Repository layout

| Path | Contents |
| --- | --- |
| [api/](api/) | Kubernetes API types. The installable CRD lives in [config/crd/](config/crd/). |
| [cmd/](cmd/) | Controller executable and optional workflow integration CLI. |
| [internal/](internal/) | Reconciliation, execution contract, Argo adapter, and observability. |
| [config/](config/) | Base Kubernetes installation, controller settings, and RBAC. |
| [docs/](docs/) | Architecture, integration, development installation, and operations. |
| [tests/](tests/) | Contract and Kind integration checks, with self-contained workflow fixtures. |

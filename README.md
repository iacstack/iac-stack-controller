# IaC Stack Controller

<div align="center">

<img src="website/static/brand/logo.svg" alt="IaC Stack Controller" width="560" />

[![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![Early alpha](https://img.shields.io/badge/status-early%20alpha-orange.svg)](CHANGELOG.md)

**Adopt. Don't rebuild.**

Bring your existing infrastructure, IaC code, and automation into a declarative Kubernetes lifecycle.

**Official website: [iacstack.io](https://iacstack.io/)** · [Documentation](https://iacstack.io/docs/) · [Releases](https://github.com/iacstack/iac-stack-controller/releases)

| Core pillar | What it gives you |
| --- | --- |
| **Seamless Adoption** · Adopt without rebuilding | Reuse existing IaC modules, infrastructure, state, and automation. Validate state ownership and locking before transferring control of an existing stack. |
| **Workflow Freedom** · Your workflows, your rules | Choose your runner, execution stages, approvals, and policy. Register a compatible Argo WorkflowTemplate and select it per stack with `workflowRef.name`. |
| **Declarative Lifecycle** · Continuous reconciliation | Manage dependencies, retries, drift checks, retention, and destruction through the Kubernetes API. Inspect progress through status, conditions, events, logs, and metrics. |

</div>

[Try the labs](https://iacstack.io/docs/labs/) · [Get started](docs/getting-started.md) · [Helm chart](charts/iacstack-controller/) · [Workflow examples](docs/workflow-examples.md) · [Bring your own pipeline](#bring-your-own-pipeline) · [API reference](docs/api-reference.md) · [Architecture](docs/architecture.md)

## What is IaC Stack Controller?

IaC Stack Controller is a Kubernetes Operator written in Go for Kubernetes API-first Infrastructure as Code orchestration. It introduces the `IaCStack` custom resource to bring existing Terraform and OpenTofu pipelines into a declarative, extensible reconciliation lifecycle. It coordinates when a stack runs and tracks the result. Argo Workflows orchestrates the selected pipeline, where your team defines how to plan, review, and apply the change.

Teams can keep their modules, state, and automation while adding reconciliation and lifecycle controls through the Kubernetes API. The distinguishing choice is workflow ownership: adapt execution to your enterprise's policies and processes instead of replacing them. [Concepts and adoption](docs/concepts.md) · [Compare execution models](https://iacstack.io/docs/concepts/choosing-a-controller/)

## How it works

### Declare an infrastructure stack

Point the stack to an IaC repository and choose a registered workflow. In this example, the workflow maps `inputs` directly to module variables.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: app-compute
spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: direct
  inputs:
    instance_type: t3.medium
    instance_count: "3"
```

You can also use inputs to express higher-level intent. For a module that resolves its configuration from `entity: br` and `environment: prod`, pass those values and let the workflow translate them into module variables. [Full stack examples and field reference](docs/api-reference.md)

### Execute the selected workflow

Use `workflowRef.name` to select the workflow registered for a stack. These examples illustrate how teams can build on the same controller and API. Checkov and Infracost currently include plan-only labs and reusable analysis steps, not validated full Argo apply pipelines.

| Example pipeline | What the lab demonstrates |
| --- | --- |
| [Direct apply](docs/workflow-examples.md#1-direct-apply) | Validate → Plan → Apply automatically in a disposable lab. |
| [Manual approval](docs/workflow-examples.md#2-manual-approval) | Validate → Plan → review in Argo → authorize and apply if approved. |
| [OPA governance](docs/workflow-examples.md#3-opa-governance) | Validate → Plan → OPA decides whether to apply automatically, ask for approval, or block. Includes automatic and approval-based drift remediation. |
| [Checkov security review](docs/workflow-examples.md#4-checkov-security-review) | Plan-only security review with Checkov; reusable step for a custom approval/apply workflow. |
| [Infracost review](docs/workflow-examples.md#5-infracost-review) | Plan-only cost review with Infracost; reusable step for a custom approval/apply workflow. |

**Illustrated below: OPA governance.** This example shows the policy decision, the optional human approval, and the controller authorization before apply.

![OPA workflow showing policy, human approval, controller authorization, and execution results](docs/diagrams/execute-selected-workflow.svg)

### Bring your own pipeline

Already have a pipeline that plans and applies your infrastructure? Keep your IaC modules, state backend, runner, and governance. Adapt your existing execution steps to an Argo `WorkflowTemplate`, use the `iacstack` CLI or the execution contract to report progress and results, and register it under your own alias.

[Integrate your pipeline](docs/workflow-examples.md#bring-your-own-workflow) · [See adoption before and after](docs/concepts.md#before-and-after)

### Reconcile over time

The controller coordinates executions as intent changes and schedules drift checks. The workflow detects drift and can remediate automatically or wait for approval. Request an explicit destroy, or configure whether deleting the stack retains or destroys its resources. [Lifecycle and drift](docs/concepts.md#lifecycle-and-drift)

## Install

Install with the versioned OCI Helm chart and matching GHCR runner images, without building Docker images locally. The initial alpha targets Linux/amd64. Follow the [Quickstart with Kind](https://iacstack.io/docs/getting-started/quickstart/) for a complete lab with ConfigMaps (no AWS account required), [run Terraform on an existing sandbox EKS cluster](https://iacstack.io/docs/eks-labs/), or [install on an existing Kubernetes cluster](https://iacstack.io/docs/getting-started/helm/). For contributors, see the [development quickstart](docs/development-quickstart.md).

## Documentation

Visit the [official documentation at iacstack.io](https://iacstack.io/docs/) for the complete English and Brazilian Portuguese guides.

- [Get started](docs/getting-started.md) — installation paths and the first stack.
- [Concepts](docs/concepts.md) — the three pillars, brownfield adoption, and reconciliation.
- [Architecture](docs/architecture.md) — component responsibilities and supported tools.
- [Workflow examples](docs/workflow-examples.md) — step-by-step behavior, configuration, and integrating your own pipeline.
- [API reference](docs/api-reference.md) — stack fields, practical manifests, and lifecycle settings.

## Project community

Early alpha: do not assume production readiness or API stability. See [changelog](CHANGELOG.md), [release process](RELEASE_PROCESS.md), [contributing](CONTRIBUTING.md), [security](SECURITY.md), [code of conduct](CODE_OF_CONDUCT.md) and [governance](GOVERNANCE.md).

## License

Project-authored code is licensed under [Apache-2.0](LICENSE). Bundled engines and dependencies retain their own licenses; the Terraform runner includes BUSL-1.1 Terraform. See [third-party notices](THIRD_PARTY_NOTICES.md). IaC Stack Controller is an independent open-source project.

---
title: What is IaC Stack Controller?
linkTitle: What is IaC Stack Controller?
description: Learn the components and the flows for creation, drift detection, and remediation.
weight: 1
---

IaC Stack Controller is a Kubernetes controller written in Go that orchestrates infrastructure provisioning and Day-2 operations. It extends the Kubernetes API with the `IaCStack` resource, watches the declared intent, and coordinates its reconciliation through workflows executed by Argo Workflows.

A Terraform or OpenTofu pipeline can provision infrastructure. The platform engineering challenge is offering a common way for teams to request changes and track them without making every team build and operate its own pipeline. An apply also doesn't, on its own, keep track of whether the infrastructure still matches what was requested.

IaC Stack connects the two through a common execution contract. An `IaCStack` records the intent in Kubernetes and shows the outcome there. The controller coordinates eligible runs; Argo Workflows executes the registered workflow. That workflow can provision infrastructure with Terraform or OpenTofu, maintain configuration with Ansible, or run scripts for Day-2 operations. A schedule or a reconciliation request through the Kubernetes API can trigger a run, but does not bypass the workflow's configured policies or approvals.

## In two minutes

- **What it does:** lets teams declare, reconcile, and track infrastructure changes through Kubernetes.
- **What you install:** IaC Stack Controller and Argo Workflows in Kubernetes. Argo Workflows is the supported execution engine; Argo CD is optional. A Kubernetes installation can use your existing cluster; a disposable local quickstart needs no cloud account.
- **What you keep:** existing modules, state backend, and scripts. GitHub Actions or GitLab CI can request reconciliation if authorized, but cannot run as an IaC Stack execution engine. Port the execution steps to an Argo WorkflowTemplate, not the state.

[Run a first stack on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) · [Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}})

## Why use it?

The platform team keeps its existing modules, state backend, and rules for executing changes. A team requesting infrastructure specifies inputs and selects a registered workflow instead of rebuilding that automation. The workflow can apply directly, wait for a review, or use a policy to decide. If a drift check finds an out-of-band change, the workflow determines whether to report it, request approval, or correct it.

## What it does not replace

- **Your tools and state.** IaC Stack coordinates reconciliation and records the result. Terraform or OpenTofu still manages your infrastructure through its own backend. The team keeps its modules, state, and locking configuration.
- **Your workflow engine or general-purpose CI.** Argo Workflows executes the pipeline you register and follows the policies and approvals you configure. You can reuse scripts from GitHub Actions, but you must adapt the workflow to Argo. If you only need CI on a pull request, or cannot run Argo Workflows, IaC Stack is not the right fit today.

## Main components

A CustomResourceDefinition, or CRD, adds the `IaCStack` type to Kubernetes. Each stack is one instance of that type.

| Component | Responsibility |
| --- | --- |
| **`IaCStack` CRD** | Adds an API resource for declaring a stack's source, inputs, workflow and lifecycle rules. The resource status shows the outcome. |
| **Controller written in Go** | Watches stacks, evaluates dependencies and suspension, schedules executions and drift checks, and records results. |
| **Argo Workflows** | Runs the chosen pipeline. It orchestrates its steps, Pods, and configured approvals. |
| **Runner** | The container that runs the scripts and tools selected by the workflow. |
| **Your pipeline** | Defines the stages, policy and approval gates, tools, and outputs. A Terraform or OpenTofu pipeline can resolve the source and backend, plan, and apply. |

The operator registers pipelines as integrations. A stack selects one through `spec.workflowRef.name`. Start with an example or register your own pipeline with your team's images, stages and governance. [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Component responsibilities]({{< relref "/docs/architecture" >}})

## How it works {#how-it-works}

{{< execution-flow >}}

The controller receives the intent and starts a run in Argo from the registered `WorkflowTemplate`. The template defines the step order, runner image, and scripts. The pipeline reads the intent and publishes its result; the controller watches the Workflow and updates stack status. If the workflow requires manual approval, Argo pauses for a person to decide. Technical authorization, when enabled, is a separate check by the controller before apply.

The Go binary `iacstack` helps the pipeline read intent and produce a result in the format the controller expects. You can change the image, tools, and steps. The execution contract is what keeps the integration working.

[Follow an execution in detail]({{< relref "/docs/how-it-works" >}}) · [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Execution contract and CLI]({{< relref "/docs/reference/execution-contract" >}})

## Three everyday flows

| Flow | What happens |
| --- | --- |
| **Create or update** | The controller starts an attempt for the new intent. The workflow validates, plans, runs its configured checks, and applies the plan when permitted. |
| **Detect drift** | The controller schedules the check on the configured interval or cron. The workflow compares desired and actual infrastructure and can report a difference, such as a change made in the cloud console. |
| **Remediate drift** | When policy allows it, the workflow corrects the difference automatically and verifies the outcome. A policy that requires review lets the plan wait for approval. |

Imagine a stack that declares three instances. The first execution plans and creates all three. If someone removes one outside IaC, a subsequent check can detect the difference. A governed workflow can restore the instance automatically or pause to let the team review the corrective plan.

**Next step: [Create your first stack on Kubernetes]({{< relref "/docs/getting-started" >}}).**

Explore [Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) and [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) to see how this interface fits GitOps, Backstage and internal developer platforms.

IaC Stack is pre-1.0: evaluate API and workflow compatibility before adopting it in production.

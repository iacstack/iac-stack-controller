---
title: What is IaC Stack Controller?
linkTitle: What is IaC Stack Controller?
description: Learn the components and the flows for creation, drift detection, and remediation.
weight: 1
---

**IaC Stack Controller keeps track of infrastructure you declare in Kubernetes**, even after Terraform finishes. An `IaCStack` specifies the code, inputs, and workflow to run. The controller watches that declaration and coordinates a new run when it changes or when a drift check is due.

## Why use it?

A traditional CI pipeline ends after apply. IaC Stack Controller adds a persistent Kubernetes declaration and a reconciliation lifecycle around that automation. You can keep your IaC code, backend and execution rules while selecting a different workflow for each stack. It is not a Terraform replacement, a state backend, a cloud provider, or a fixed plan/apply pipeline. The current execution integration is Argo Workflows; existing GitHub Actions workflows must be adapted, not registered as-is.

A platform operator installs the controller and registers trusted workflow templates. A workflow author builds the runner and pipeline. A stack consumer selects an alias and supplies inputs without needing to recreate that automation.

## Main components

A CustomResourceDefinition, or CRD, adds the `IaCStack` type to Kubernetes. Each stack is one instance of that type.

| Component | Responsibility |
| --- | --- |
| **`IaCStack` CRD** | Adds an API resource for declaring a stack's source, inputs, workflow and lifecycle rules. The resource status shows the outcome. |
| **Controller written in Go** | Watches stacks, evaluates dependencies and suspension, schedules executions and drift checks, and records results. |
| **Argo Workflows** | Runs the chosen pipeline. It orchestrates its steps, Pods, and configured approvals. |
| **Runner** | The container that runs the scripts and tools selected by the workflow. |
| **Your pipeline** | Defines how to resolve the source and backend, create a plan, evaluate policy, request approval, and apply with Terraform or OpenTofu. |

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
| **Detect drift** | At the configured interval, the controller schedules a check. The workflow compares desired and actual infrastructure and can report a difference, such as a change made in the cloud console. |
| **Remediate drift** | When policy allows it, the workflow corrects the difference automatically and verifies the outcome. A policy that requires review lets the plan wait for approval. |

Imagine a stack that declares three instances. The first execution plans and creates all three. If someone removes one outside IaC, a subsequent check can detect the difference. A governed workflow can restore the instance automatically or pause to let the team review the corrective plan.

[Get started]({{< relref "/docs/getting-started" >}}) · [Try it on Kind]({{< relref "/docs/getting-started/quickstart" >}})

Explore [Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) and [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) to see how this interface fits GitOps, Backstage and internal developer platforms.

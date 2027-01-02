---
title: What is IaC Stack Controller?
linkTitle: What is IaC Stack Controller?
description: Learn the components and the flows for creation, drift detection, and remediation.
keywords: ["what is IaC Stack", "what is IaCStack"]
weight: 1
---

Your team already has a Terraform module and a pipeline that applies it. A week later, someone changes a resource from the cloud console. Who spots the difference? Who can approve a repair? Where does the team check the result?

**IaC Stack is an open-source Kubernetes controller for infrastructure as code.** A Stack (`IaCStack`) is a persistent Kubernetes resource. Its `spec` describes the code, inputs and workflow to use. Its `status` reports what the controller last observed. You can follow the same Stack across many runs.

The controller checks dependencies and starts your workflow when a check is due. The workflow compares the target with the code. If they differ, it can report the **drift**, wait for approval or repair and verify the change according to your policy. [Why use Kubernetes for this?]({{< relref "/docs/concepts/kubernetes-api-first" >}})

**Need a whole environment?** The platform can offer several Stacks together in a catalog. A team submits one `IaCStackComposition`. The controller creates the child Stacks and reports progress on the request. [Compare a Stack and a Composition]({{< relref "/docs/concepts" >}}).

## Start with one automation

1. **Connect it.** The platform team registers an Argo `WorkflowTemplate` or a Tekton `Pipeline`. A shared [execution contract]({{< relref "/docs/reference/execution-contract" >}}) defines the inputs and results. Your team chooses the tools, runner identity and checks.
2. **Make it available.** Submit a stack with `kubectl` or let Argo CD or Flux sync it from Git. An authorized user can request an operation and follow it with [the CLI]({{< relref "/docs/reference/operator-cli" >}}).
3. **Decide what happens later.** Run maintenance [on demand]({{< relref "/docs/reference/run-requests" >}}) or [schedule reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) to find drift. You can start with read-only checks and add a review or a window for periodic repairs.

[Try a local stack]({{< relref "/docs/getting-started/quickstart" >}}) · [Connect an existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}})

## Who owns what?

- **Your tools and state.** IaC Stack coordinates reconciliation and records the result. Terraform or OpenTofu still manages your infrastructure through its own backend. The team keeps its modules, state, and locking configuration.
- **Execution and CI.** The engine runs the registered pipeline. Argo Workflows is the default. Tekton Pipelines is supported through explicitly configured authorized profiles. To reuse GitHub Actions scripts, adapt them to the IaCStack execution contract. Keep pull request checks in your CI system.

## Main components

A CustomResourceDefinition, or CRD, adds the `IaCStack` type to Kubernetes. Each stack is one instance of that type.

| Component | Responsibility |
| --- | --- |
| **`IaCStack` CRD** | Adds an API resource for declaring a stack's source, inputs, workflow and lifecycle rules. The resource status shows the outcome. |
| **Controller written in Go** | Watches stacks, evaluates dependencies and suspension, schedules executions and drift checks, and records results. |
| **Argo Workflows** | Creates a Workflow from a WorkflowTemplate. A managed review uses a suspend step. |
| **Tekton Pipelines** | Runs a Pipeline as a PipelineRun. TaskRuns publish results. A CustomRun waits for a managed decision. |
| **Runner** | The container that runs the scripts and tools selected by the workflow. |
| **Your pipeline** | Defines the stages, policy and approval gates, tools, and outputs. A Terraform or OpenTofu pipeline can resolve the source and backend, plan, and apply. |

The operator registers pipelines as integrations. A stack selects one through `spec.workflowRef.name`. Start with an example or register your own pipeline with your team's images, stages and governance. [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Tekton roles]({{< relref "/docs/reference/tekton-roles" >}}) · [Component responsibilities]({{< relref "/docs/architecture" >}})

## How it works {#how-it-works}

{{< execution-flow >}}

The controller resolves `workflowRef.name` against a static alias or an authorized profile. The selected engine runs the steps. In the manual guides the reviewer approves the exact plan, then the controller checks authorization and the runner claims the attempt before writing.

The Go binary `iacstack` helps the pipeline read intent and produce a result in the format the controller expects. You can change the image, tools, and steps. The execution contract is what keeps the integration working.

[Follow an execution in detail]({{< relref "/docs/how-it-works" >}}) · [Configure workflows in Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Execution contract and CLI]({{< relref "/docs/reference/execution-contract" >}})

## Three everyday flows

| Flow | What happens |
| --- | --- |
| **Create or update** | The controller starts an attempt for the new intent. The workflow validates, plans, runs its configured checks, and applies the plan when permitted. |
| **Detect drift** | The controller schedules the check on the configured interval or cron. The workflow compares desired and actual infrastructure and can report a difference, such as a change made in the cloud console. |
| **Remediate drift** | When policy allows it, the workflow corrects the difference automatically and verifies the outcome. A policy that requires review lets the plan wait for approval. |

Imagine a stack that declares three instances. The first execution plans and creates all three. If someone removes one outside IaC, a subsequent check can detect the difference. A governed workflow can restore the instance automatically or pause to let the team review the corrective plan.

**[Create your first Stack on Kind]({{< relref "/docs/getting-started/quickstart" >}})** or learn how to [review a plan]({{< relref "/docs/operations/approval" >}}) and [investigate a failure]({{< relref "/docs/operations/observability" >}}).

Explore [Why Kubernetes?]({{< relref "/docs/concepts/kubernetes-api-first" >}}) and [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) to see how this interface fits GitOps, Backstage and internal developer platforms.

IaC Stack is still pre-1.0. Evaluate API and workflow compatibility before adopting it in production.

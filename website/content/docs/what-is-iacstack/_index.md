---
title: What is IaC Stack Controller?
linkTitle: What is IaC Stack Controller?
description: Learn the components and the flows for creation, drift detection, and remediation.
weight: 1
---


A team needs an environment. Your module already creates it, but who can request it? Where can they see a pending approval? A week later, how do you know the environment still matches the request?

IaC Stack is an open-source control center for infrastructure on Kubernetes. The team declares an `IaCStack` with the workflow and inputs. The controller checks dependencies, coordinates each attempt and records the outcome on that same resource. The workflow runs your module, playbook or script and verifies the result.

Need to deliver a whole environment? The platform can group several Stacks into a catalog offering. A team submits one `IaCStackComposition` with the offering’s parameters. The Controller creates the child Stacks and reports progress on the request. [Try two services on Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

## Start with one automation

1. **Connect it.** The platform team registers an Argo `WorkflowTemplate` or a Tekton `Pipeline`. A shared [execution contract]({{< relref "/docs/reference/execution-contract" >}}) defines the inputs and results. Your team chooses the tools, runner identity and checks.
2. **Make it available.** Submit a stack with `kubectl` or let Argo CD or Flux sync it from Git. An authorized user can request an operation and follow it with [the CLI]({{< relref "/docs/reference/operator-cli" >}}).
3. **Decide what happens later.** Run maintenance [on demand]({{< relref "/docs/reference/run-requests" >}}) or [schedule reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) to find drift. You can start with read-only checks and add a review or a window for periodic repairs.

[Try a local stack]({{< relref "/docs/getting-started/quickstart" >}}) · [Connect an existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}})

## Who owns what?

- **Your tools and state.** IaC Stack coordinates reconciliation and records the result. Terraform or OpenTofu still manages your infrastructure through its own backend. The team keeps its modules, state, and locking configuration.
- **Your workflow engine or general-purpose CI.** The engine runs the registered pipeline. Argo Workflows is the default. Tekton Pipelines is supported through explicitly configured authorized profiles. To reuse GitHub Actions scripts, adapt them to the IaCStack execution contract. Keep pull request checks in your CI system.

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

**Next step: [Create your first stack on Kubernetes]({{< relref "/docs/getting-started" >}}).**

Explore [Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) and [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) to see how this interface fits GitOps, Backstage and internal developer platforms.

IaC Stack is pre-1.0: evaluate API and workflow compatibility before adopting it in production.

---
title: How it works
description: Follow stack intent from the Kubernetes API through Argo Workflows.
weight: 30
---

1. **Declare intent.** An `IaCStack` specifies a source, revision, inputs and a workflow alias. Inputs can map directly to IaC variables or describe higher-level intent resolved by the workflow.
2. **Coordinate execution.** The controller evaluates the stack dependencies and scheduling rules, then submits the intent to the registered Argo Workflows integration.
3. **Run the workflow.** The workflow resolves and binds the source and target, plans, applies its governance rules and reports the outcome. Workflows with authorization enabled claim the grant for the current intent before applying.
4. **Reconcile over time.** The controller records the outcome and schedules follow-up work. A compatible workflow detects drift and decides whether to correct it automatically or wait for approval. The stack can request explicit destroy or choose a policy for retaining or destroying resources on deletion.

[Architecture diagrams](https://github.com/iacstack/iac-stack-controller/blob/main/docs/architecture.md) · [Workflow tutorials]({{< relref "/docs/tutorials" >}})

---
title: Components
weight: 21
---

Think of a team requesting a page with two NGINX replicas. Which part makes it happen?

## What you request

- **IaCStack** · A Kubernetes object with the desired configuration. Its `spec` selects a source revision, inputs and a workflow. The Controller reports what happened in `status`. It can represent a capability, such as provisioning a server with Terraform, configuring it with Ansible or checking the application with a script.
- **IaCStackComposition** · The offer can combine these capabilities into a reusable Golden Path. The Composition is the team’s specific request. The Controller creates a child Stack for each part, such as Echo and NGINX. Each child has its own plan, decision and result.

## Who runs the work

A GitOps agent can sync the reviewed YAML to Kubernetes. You can also submit it with `kubectl`. A Git merge alone neither synchronizes the cluster nor approves a plan.

The **Controller** observes the Stack, checks dependencies and requests a run from an authorized engine. The platform registers a reusable definition. Each attempt has its own execution object.

| Engine | Definition | Execution |
| --- | --- | --- |
| Argo Workflows | WorkflowTemplate | Workflow |
| Tekton Pipelines | Pipeline | PipelineRun |

The **runner** is the environment where tools such as Terraform run. The **execution contract** delivers the effective intent and attempt identity to the workflow. The workflow returns evidence and a structured result. The Controller checks the evidence and writes Stack status.

## Follow the NGINX example

1. The runner compares the requested replica count with the target. Terraform tracks managed resources in its **state**, stored in a backend such as a lab volume or S3. Stack status does not replace this file.
2. With manual **approval**, review the plan for this attempt and approve its Plan ID. The runner still needs technical authorization to apply. Verify that both replicas are ready.
3. An offer parameter can set a typed input such as page text. `dependsOn` sets order. To pass a value, NGINX publishes a public output and a consumer selects it with `inputRefs`. Output Contracts V2 help identify which consumers a change could affect.

Adding an OPA check builds a step inside one workflow. A Composition coordinates separate Stacks.

[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) · [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}) · [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}})

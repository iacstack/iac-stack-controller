---
title: Components
weight: 21
---

Imagine your team needs a web environment. How do you get from one request to an NGINX page served through a load balancer?

## Four Stacks for a web environment

An **IaCStack** is a Kubernetes object that can represent a capability. In `spec`, `sourceRef` points to the code and its revision, `workflowRef.name` selects how to run it and `inputs` supplies typed values. Consider each Stack separately. The workflow names below are examples defined by the platform.

1. **Network.** The `terraform` workflow runs a module that takes an address range and creates a VPC and its subnets. The Stack publishes the network ID (`vpc_id`) and the subnet list (`subnet_ids`).
2. **Web infrastructure.** The same `terraform` workflow runs a different module. Using the network details, it creates an EC2 instance and a load balancer. The module registers that instance in the load balancer’s target group. The Stack publishes the Ansible target (`server_target`) and the load balancer URL (`endpoint`).
3. **Configuration.** The `ansible` workflow receives `server_target` and the page text. Its playbook installs, configures and starts NGINX on the EC2 instance.
4. **Verification.** The `http-check` workflow runs a script that requests `endpoint`. It retries for a limited time until it receives HTTP 200 and the expected text. If the deadline passes without both, the step fails. The execution contract carries the result back without requiring another public output.

## One request through a Golden Path

The platform groups these four definitions into a catalog offer. This **Golden Path** defines the parts, their order, how data flows and what the team supplies. The team submits an **IaCStackComposition**, a specific request for that offer. The Controller creates four child Stacks from the definitions, each with its own execution. It does not import existing instances.

- **Parameters.** The team supplies “Hello” once. The offer maps that text to the page content for configuration and the expected response for verification.
- **Order.** With `dependsOn`, infrastructure waits for the network and configuration waits for infrastructure. Verification depends directly on both configuration and infrastructure.
- **Data.** With `inputRefs`, infrastructure reads the network’s public outputs. Configuration receives the target and verification receives the URL, both published by infrastructure. This lets the script wait for NGINX to be ready and test the load balancer address.

## What can you reuse?

- In another Golden Path, keep the EC2 module and Terraform workflow and switch the playbook to configure a different kind of server.
- Point the NGINX playbook at another compatible server.
- Change the URL and expected text to use the same script in another environment.

Each environment keeps its own instances and state.

## Who runs the work

A GitOps agent can sync the reviewed YAML to Kubernetes. You can also submit it with `kubectl`. A Git merge alone neither synchronizes the cluster nor approves a plan.

The **Controller** observes the Stack, checks dependencies and requests a run from an authorized engine. The platform registers a reusable definition. Each attempt has its own execution object.

| Engine | Definition | Execution |
| --- | --- | --- |
| Argo Workflows | WorkflowTemplate | Workflow |
| Tekton Pipelines | Pipeline | PipelineRun |

The **runner** is the environment where tools such as Terraform run. The **execution contract** delivers the effective intent and attempt identity to the workflow. The workflow returns evidence and a structured result. The Controller checks the evidence and writes Stack status.

Terraform tracks managed resources in its **state**, stored in a backend such as S3. With manual **approval**, review the plan for this attempt and approve its Plan ID. The runner still needs technical authorization to apply.

OPA can evaluate a plan within a workflow. The Composition coordinates the Stacks. Output Contracts V2 help identify who might be affected by an output change.

For hands-on practice in Kind, use the smaller Echo and NGINX example with its optional HTTP check.

[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) · [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}) · [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}})

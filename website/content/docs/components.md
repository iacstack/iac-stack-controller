---
title: Components
weight: 21
---

## What each component does {#who-runs-the-work}

- **IaCStack** declares a capability in Kubernetes. In `spec`, `sourceRef` points to the code and its revision, `workflowRef.name` selects an authorized workflow and `inputs` supplies typed values.
- **IaCStackComposition** requests a catalog offer. Each part of the offer has its own child Stack and execution.
- **Controller** watches requests, creates child Stacks, checks dependencies and coordinates attempts. It verifies evidence and writes the result to `status`.
- **Execution engine** coordinates the steps. In Argo Workflows, a `WorkflowTemplate` defines the steps and a `Workflow` represents one run. In Tekton Pipelines, the equivalents are `Pipeline` and `PipelineRun`.
- **Runner** provides the environment where tools run the code, such as a Terraform module, an Ansible playbook or a script.
- **Execution contract** defines how the workflow receives the effective intent and attempt identity and returns evidence and a structured result to the Controller.
- **State and backend** work together. Terraform tracks the resources it manages in its state. The backend stores that state, for example on a volume or in S3.

## Example of how the components work together {#four-stacks-for-a-web-environment}

A team wants to serve an NGINX page through a load balancer. Consider the four Stacks in this environment. The workflow names are illustrative.

1. **Network.** The `terraform` workflow runs a module that receives an address range through `inputs`, creates a VPC and subnets and publishes `vpc_id` and `subnet_ids`.
2. **Web infrastructure.** This Stack keeps `workflowRef.name: terraform` and changes `sourceRef` to select another module. Using the network details, the module creates an EC2 instance and a load balancer and registers the instance in the target group. The Stack publishes the Ansible target (`server_target`) and the load balancer URL (`endpoint`).
3. **Configuration.** The `ansible` workflow receives the target and the page text. The playbook installs, configures and starts NGINX on the EC2 instance.
4. **Verification.** The `http-check` workflow runs a script that requests the URL until it receives HTTP 200 with the expected text. If the deadline expires, the check fails. The script provides execution evidence without requiring another public output.

### One attempt on the infrastructure Stack

A GitOps agent can deliver the manifest to Kubernetes after a merge. Once the network is ready, the Controller requests a run from the engine. Argo creates a `Workflow` or Tekton creates a `PipelineRun`. The runner reads state from the backend and generates a plan for the EC2 instance and load balancer.

The workflow can evaluate the plan with OPA. With manual approval, the reviewer checks the plan and approves it using the Plan ID for this attempt. The runner still needs technical authorization to apply. After verification, the Controller validates the contract result and records evidence and public outputs in Stack `status`.

## One request through a Golden Path

The platform combines the four capabilities into a reusable catalog offer, the **Golden Path**. The team submits an **IaCStackComposition** and the Controller creates four child Stacks from the offer.

- **Parameters.** The team supplies “Hello” once. The offer uses it as the page text and the expected response.
- **Order.** With `dependsOn`, infrastructure waits for the network and configuration waits for infrastructure. Verification depends directly on both configuration and infrastructure.
- **Data.** With `inputRefs`, infrastructure reads the network IDs. Configuration receives `server_target` and verification receives `endpoint`, both from infrastructure. This lets the script wait for NGINX configuration and test the load balancer URL.

[Output Contracts V2]({{< relref "/docs/platform-090/impact" >}}) help identify consumers that a change could affect. For a smaller hands-on example, start with [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) or follow the optional HTTP check in [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}).

## What can you reuse?

- In another Golden Path, keep the EC2 module and Terraform workflow and switch the playbook to configure a different kind of server.
- Point the NGINX playbook at another compatible server.
- Change the URL and expected text to use the same script in another environment.

Each environment keeps its own instances and state.

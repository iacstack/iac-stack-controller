---
title: Reference architectures
description: Explore platform topologies and ways to apply IaC Stack Controller in real-world designs.
weight: 24
---

IaC Stack Controller fits into existing infrastructure and delivery systems. These reference designs show **how the components can work together**, without prescribing a platform topology or requiring every integration.

There are two complementary perspectives: **where the platform runs** and **what IaC Stack is used for**. Choose a topology for ownership and isolation, then combine it with the usage patterns that fit your team.

The reference diagrams use Argo Workflows for execution. With [Tekton]({{< relref "/docs/getting-started/tekton-kind" >}}), substitute a Pipeline and PipelineRun at that layer. Argo CD, where shown, delivers manifests.

## Platform engineering

| Architecture | When to consider it |
| --- | --- |
| [Centralized GitOps]({{< relref "/docs/reference-architectures/platform/centralized" >}}) | One platform team manages infrastructure and application delivery across multiple teams and environments. |
| [Hub-and-Spoke]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) | A central hub provisions and bootstraps domain clusters, which operate locally. |
| [Distributed platform]({{< relref "/docs/reference-architectures/platform/distributed" >}}) | Domains need independent execution, access, and upgrade schedules while consuming common standards. |

## IaC Stack use cases

| Architecture | What it shows |
| --- | --- |
| [Terraform / OpenTofu]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) | Governed provisioning, approval, verification, and drift detection. |
| [Terraform / OpenTofu + Ansible]({{< relref "/docs/reference-architectures/patterns/terraform-ansible" >}}) | How provisioning and configuration can share a single workflow or connect through trusted outputs and dependencies. |
| [Day 2 operations]({{< relref "/docs/reference-architectures/patterns/day2" >}}) | Run reusable playbooks, scripts, and CLIs against existing resources. |
| [Self-service with Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) | [Backstage plugin v0.5.0](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.5.0) · GitOps and access controls |
| [Event-driven and OnDemand]({{< relref "/docs/reference-architectures/patterns/event-driven" >}}) | An authenticated adapter maps an alert or webhook to an individual run request. |

Select a diagram to open it at full size. The diagrams are conceptual design examples, not a deployment certification matrix. Each page describes the flow, repository and ownership boundaries, trade-offs and links to relevant implementation guides. The sample repository names and cloud resources are illustrative.

For example, a team using the [Hub-and-Spoke topology]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) can publish a [Backstage template]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) that opens a database PR in a spoke’s repository. The spoke’s [Terraform or OpenTofu workflow]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) provisions the database under that domain’s identity.

## Shared principles

- Git stores the intended configuration. It is not the backend state or a place for plain-text credentials.
- Argo CD delivers manifests; IaC Stack Controller coordinates infrastructure attempts; Argo Workflows executes the selected workflow.
- Governance is determined by the workflow and the target's permissions. [IaC Policy Gate](https://policygate.iacstack.io/) is an optional policy evaluation integration.
- A successful manifest sync does not imply infrastructure convergence or application health. Observe each layer independently.

Start with [the controller architecture]({{< relref "/docs/architecture" >}}), [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}), and the [execution contract]({{< relref "/docs/reference/execution-contract" >}}) for implementation boundaries.

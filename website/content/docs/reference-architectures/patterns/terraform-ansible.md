---
title: Terraform / OpenTofu + Ansible
description: Connect reusable provisioning and configuration workflows using a dependency and an explicit handoff.
weight: 20
---

Creating infrastructure is only one part of delivering a working resource. Terraform or OpenTofu can provision a server, while Ansible installs software, applies configuration and verifies that the service actually works. IaC Stack provides a common orchestration contract around both operations.

[![Two IaCStacks coordinate independent provisioning and Ansible configuration, with a dependency and an explicit infrastructure output.]({{< site-asset "media/reference-architectures/05-terraform-ansible.en.svg" >}})]({{< site-asset "media/reference-architectures/05-terraform-ansible.en.svg" >}})

## How the architecture works

1. Version two IaCStack declarations in Git. The first selects a Terraform/OpenTofu workflow and the second selects an Ansible workflow. Set the configuration stack's dependency (`spec.dependsOn`) on the provisioning stack in the same namespace.
2. The first workflow provisions and verifies the infrastructure. If required, evaluate the plan with [IaC Policy Gate](https://policygate.iacstack.io/) before applying. The provisioning workflow owns state, provider identity and the verified result.
3. Publish the target identifier or connection metadata through a trusted integration, such as the ConfigMap in the diagram, which holds only the non-secret host ID, or a parameter store, and give the configuration runner permission to consume it. For apply, the controller waits for the prerequisite to be Ready for its current intent and generation. Give the Ansible runner read access to the target ID and obtain its connection credentials separately.
4. The configuration workflow resolves the verified target, waits for connectivity, checks enrollment, runs the idempotent Ansible playbook and verifies the service. Report both outcomes separately through the [execution contract]({{< relref "/docs/reference/execution-contract" >}}).

For example, Terraform creates a VM and publishes its identifier. Ansible consumes that identifier, waits for the approved connection path, installs Nginx and checks HTTP health. Credentials are fetched independently through authorized identities.

## Example repository boundaries

| Repository | Owner and contents |
| --- | --- |
| `iac-modules` | Infrastructure team: network and server modules, versioned independently. |
| `configuration-playbooks` | Configuration team: playbooks, roles and inventory schema. |
| `infra-gitops` | Squad: `uat/server.yaml`, `uat/configuration.yaml`; the reviewed declarations for the two workflows. |
| `platform-config` | Platform: registered workflow aliases, runner images, identities, artifact and output-store contracts. |

An approved PR changes one or both declarations. Promote their revisions independently when possible; the application deployment can proceed when the required infrastructure and configuration are verified.

## Trade-offs

- **Separate stacks** provide independent ownership, diagnostics, retry paths and lifecycle schedules. They require a trusted handoff, stable target identity, and readiness checks.
- **One composed workflow** can also run both engines inside one attempt, simplifying a tightly coupled delivery. The workflow then owns the order, error handling and evidence of both phases.
- An Ansible check does not replace a Terraform plan or a policy evaluation. Avoid sharing the same state writer between independent workflows.

## Go deeper

[Bring an Ansible playbook]({{< relref "/docs/tutorials/ansible" >}}) · [IaCStack API and dependencies]({{< relref "/docs/reference/iacstack-api" >}}) · [Create a workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [Policy Gate documentation](https://policygate.iacstack.io/)

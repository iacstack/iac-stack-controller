---
title: IaC Stack Controller
description: Kubernetes controller for orchestrating provisioning and Day-2 operations with Terraform, OpenTofu, Ansible, and scripts.
---

**Orchestrate infrastructure changes on Kubernetes**

Development preview · [Run on demand]({{< relref "/docs/operations/orchestration#run-on-demand" >}}) · [Monitor and repair drift]({{< relref "/docs/operations/orchestration#monitor-and-repair-drift" >}})

IaC Stack is a Kubernetes controller that orchestrates provisioning with Terraform and OpenTofu, configuration with Ansible, and routines triggered on a schedule or through the API.

With v0.7.0, you can select native templates by name and inspect retained executions with the kubectl plugin. Argo remains the default. Tekton is experimental and opt-in.

> The v0.7.0 guides require matching assets from [official releases](https://github.com/iacstack/iac-stack-controller/releases). If any are missing, wait for publication.

Reuse your modules and state backend. Keep approvals and diagnostics in the same workflow while respecting cluster RBAC.

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.7.0 plugin, chart and runner together.

[Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS sandbox]({{< relref "/docs/eks-labs" >}})

## Three principles

- **Seamless Adoption.** Reuse existing modules, state and automation after validating state ownership and locking.
- **Workflow Freedom.** Define your runner, stages, policy and approvals in Argo Workflows.
- **Declarative Lifecycle.** Reconcile desired state, coordinate drift checks and track each stack through the Kubernetes API.

- [Add IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): learn Plan → Gate → apply, review or deny; [harden your workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) separately.

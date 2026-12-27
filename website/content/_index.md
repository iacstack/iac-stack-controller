---
title: IaC Stack Controller
description: Kubernetes controller for orchestrating provisioning and Day-2 operations with Terraform, OpenTofu, Ansible, and scripts.
---

**Orchestrate infrastructure changes on Kubernetes**

v0.8.0 · [Run on demand]({{< relref "/docs/operations/orchestration#run-on-demand" >}}) · [Monitor and repair drift]({{< relref "/docs/operations/orchestration#monitor-and-repair-drift" >}})

IaC Stack is a Kubernetes controller that orchestrates provisioning with Terraform and OpenTofu, configuration with Ansible, and routines triggered on a schedule or through the API.

With v0.8.0, you can select native templates by name and inspect retained executions with the kubectl plugin. Argo remains the default. Tekton Pipelines is supported and requires explicit configuration.

> [Download the v0.8.0 plugin](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0) and verify the SHA-256 checksum before installation.

Reuse your modules and state backend. Keep approvals and diagnostics in the same workflow while respecting cluster RBAC.

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.8.0 plugin, chart and runner together.

[Kubernetes · PVC]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind · PVC]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS · S3]({{< relref "/docs/eks-labs/s3" >}})

[Compare all six Argo and Tekton Quickstarts]({{< relref "/docs/getting-started" >}})

## Three principles

- **Seamless Adoption.** Reuse existing modules, state and automation after validating state ownership and locking.
- **Workflow Freedom.** Define your runner, stages, policy and approvals in Argo Workflows.
- **Declarative Lifecycle.** Reconcile desired state, coordinate drift checks and track each stack through the Kubernetes API.

- [Add IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): learn Plan → Gate → apply, review or deny; [harden your workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) separately.

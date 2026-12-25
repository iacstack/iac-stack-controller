---
title: IaC Stack Controller
description: Kubernetes controller for orchestrating provisioning and Day-2 operations with Terraform, OpenTofu, Ansible, and scripts.
---

**A consistent way to request, approve, and track infrastructure changes.**

IaC Stack is a Kubernetes controller that orchestrates provisioning with Terraform and OpenTofu, configuration with Ansible, and routines triggered on a schedule or through the API.

The [v0.6.0 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.6.0) adds periodic drift remediation windows, delegated retry and dependency checks. Argo remains the default. Tekton is experimental and opt-in.

Reuse your modules and state backend. Keep approvals and diagnostics in the same workflow while respecting cluster RBAC.

[Start with manual approval]({{< relref "/docs/getting-started/manual-quickstart" >}}) · [How it works]({{< relref "/docs/what-is-iacstack" >}}#how-it-works) · [Explore the workflows]({{< relref "/docs/tutorials" >}})

## Three principles

- **Seamless Adoption.** Reuse existing modules, state and automation after validating state ownership and locking.
- **Workflow Freedom.** Define your runner, stages, policy and approvals in Argo Workflows.
- **Declarative Lifecycle.** Reconcile desired state, coordinate drift checks and track each stack through the Kubernetes API.

- [Add IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): learn Plan → Gate → apply, review or deny; [harden your workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) separately.

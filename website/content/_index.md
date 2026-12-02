---
title: IaC Stack Controller
---

**Adopt. Don't rebuild.**

Bring your existing infrastructure, IaC code, and automation into a declarative Kubernetes lifecycle. The controller manages when stacks run and tracks their outcomes. Your team decides how each workflow plans, reviews, and applies a change.

[Get started]({{< relref "/docs/getting-started" >}}) · [How it works]({{< relref "/docs/what-is-iacstack" >}}#how-it-works) · [Explore the workflows]({{< relref "/docs/tutorials" >}})

## Three principles

- **Seamless Adoption.** Reuse existing modules, state and automation after validating state ownership and locking.
- **Workflow Freedom.** Define your runner, stages, policy and approvals in Argo Workflows.
- **Declarative Lifecycle.** Reconcile desired state, coordinate drift checks and track each stack through the Kubernetes API.

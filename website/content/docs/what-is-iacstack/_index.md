---
title: What is IaC Stack Controller?
linkTitle: What is IaC Stack?
description: Understand the purpose of the controller and how it works with your pipelines.
weight: 5
---

IaC Stack Controller lets you manage infrastructure through the Kubernetes API. You declare an `IaCStack` with the source of your IaC code, its inputs, and a registered workflow. The controller reconciles that declaration as the desired state changes.

The **controller** coordinates when to run, evaluates dependencies, schedules drift checks, and records each attempt's result on the stack. **Argo Workflows** runs the pipeline you choose. That pipeline defines how to plan, review, apply, and verify a change.

You can adopt it while keeping existing Terraform or OpenTofu modules, state, and the execution logic your team already uses. The same API can drive a simple workflow or one with policy and manual approval.

[Get started]({{< relref "/docs/getting-started" >}}) · [How it works]({{< relref "/docs/how-it-works" >}})

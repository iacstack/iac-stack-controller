---
title: Concepts
description: Learn why teams adopt the controller and how it fits with GitOps.
weight: 20
---

## Why use IaC Stack Controller?

A pipeline can already plan and apply infrastructure. An `IaCStack` adds persistent intent and a Kubernetes-native lifecycle. The controller evaluates dependencies, coordinates retries and drift checks, and records the result. The backend and workflow keep responsibility for state locking and ownership.

## Bring your existing automation

If GitHub Actions already manages a stack, identify the steps that resolve the source, plan, approve and apply. Reuse the IaC modules, state backend and runner where they fit. Adapt the execution steps to an Argo WorkflowTemplate and connect it through the execution contract.

Before transferring control, verify the resolved source, credentials, target and state binding. Disable write access from the previous automation during the handoff and review the first plan against the existing resources.

![Before and after workflow adoption]({{< site-asset "diagrams/seamless-adoption.svg" >}})

## Where GitOps fits

A GitOps tool can sync `IaCStack` manifests from Git into Kubernetes. IaC Stack Controller reconciles the infrastructure intent represented by those objects, while Argo Workflows executes the selected workflow. Teams can also submit stack manifests directly through the Kubernetes API.

For platform teams, the API can back self-service templates that expose approved workflow aliases. See [How it works]({{< relref "/docs/how-it-works" >}}) for the component boundaries.

---
title: Platform engineering
linkTitle: Platform engineering
description: Reference topologies for organizing GitOps, execution clusters, and teams.
weight: 10
---

These three reference architectures show different ways to organize an internal platform using IaC Stack and Argo CD. Start with ownership and the required isolation between environments, then choose where the controllers and workflows will run.

| Architecture | When it fits |
| --- | --- |
| [Centralized GitOps]({{< relref "/docs/reference-architectures/platform/centralized" >}}) | One platform team manages infrastructure execution and application delivery across environments. |
| [Hub-and-Spoke]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) | A central platform provisions domain infrastructure, while each spoke manages its workloads and local resources. |
| [Distributed platform]({{< relref "/docs/reference-architectures/platform/distributed" >}}) | Domains need independent operational ownership and failure boundaries, with shared platform standards. |

The application and infrastructure delivery paths have different responsibilities. Argo CD syncs declarations to Kubernetes; IaC Stack coordinates the lifecycle of infrastructure intents; Argo Workflows executes the selected workflow. Git repositories can carry both kinds of declaration, but a synced manifest does not mean its cloud resource has already been created.

These are illustrative design patterns, not a fixed platform distribution. Choose a topology based on your teams, access model, and operating requirements. The [product architecture]({{< relref "/docs/architecture" >}}) explains the responsibilities of each component.

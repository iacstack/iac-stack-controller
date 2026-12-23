---
title: IaC Stack usage patterns
description: Five reference designs for infrastructure provisioning, configuration, and operations.
weight: 20
---

The same IaC Stack Controller can coordinate workflows for different types of infrastructure work. These five designs illustrate how to connect the Kubernetes declaration, your repositories, execution tools, and operational feedback. Use them with any of the [platform topologies]({{< relref "/docs/reference-architectures/platform" >}}).

| Pattern | When it fits |
| --- | --- |
| [Terraform / OpenTofu]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) | Provision and continually verify resources using existing modules, state and governance. |
| [Terraform / OpenTofu + Ansible]({{< relref "/docs/reference-architectures/patterns/terraform-ansible" >}}) | Provision a resource, then configure and verify it independently. |
| [Day 2 operations]({{< relref "/docs/reference-architectures/patterns/day2" >}}) | Run a scheduled or requested operational routine with Ansible, shell or a CLI. |
| [Self-service with Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) | Offer a catalog and a governed request path without sharing cloud credentials. |
| [Event-driven operations]({{< relref "/docs/reference-architectures/patterns/event-driven" >}}) | Translate external events into authenticated, individually tracked requests. |

These are reference architectures, not installation procedures or claims that every deployment shown has been qualified. The [Guides]({{< relref "/docs/tutorials" >}}) and [Labs]({{< relref "/docs/labs" >}}) provide the practical entry points.

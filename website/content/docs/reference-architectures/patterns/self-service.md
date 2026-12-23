---
title: Self-service with Backstage
description: Offer approved infrastructure capabilities through a developer portal, GitOps and the IaC Stack contract.
weight: 40
---

A squad should be able to ask for a capability such as a database or an application environment without knowing every Terraform module, runner and cloud identity involved. In this reference architecture, Backstage provides the experience, Git holds durable intent, and IaC Stack coordinates infrastructure execution.

[![Backstage self-service: a squad selects a catalog capability, creates a Git request and follows governed infrastructure delivery and the application release.]({{< site-asset "media/reference-architectures/07-self-service.en.svg" >}})]({{< site-asset "media/reference-architectures/07-self-service.en.svg" >}})

## How the architecture works

1. A [Backstage Software Template](https://backstage.io/docs/features/software-templates/) asks for the environment, capability and permitted business inputs. A catalog entity records ownership and links to the relevant repositories.
2. The team configures a scaffolder action with permission to open a PR in the infrastructure repository. The template renders the IaCStack declarations and uses that action to propose the change. A reviewer checks the requested capability, environment and inputs. After merge, Argo CD syncs the declarations to the appropriate Kubernetes cluster.
3. IaC Stack coordinates the registered workflows. Terraform/OpenTofu provisions infrastructure and, if configured, [IaC Policy Gate](https://policygate.iacstack.io/) evaluates the plan. Human approval and technical authorization remain separate from Git approval.
4. A trusted workflow publishes approved connection metadata and secret references. The application delivery process uses its own CI build, OCI image digest and release PR, and deploys only when the required infrastructure is verified. Argo CD syncs the application manifests; health checks confirm availability.

A catalog entry identifies an owner; it is not authorization to alter infrastructure. The portal is not the execution engine.

## Example repository boundaries

| Repository | Owner and contents |
| --- | --- |
| `service-catalog` | Platform: software templates, capability versions and catalog definitions. |
| `platform-config` | Platform: workflow aliases, identities and policy mappings. |
| `infra-gitops` | Squad: reviewed environment-specific IaCStack declarations and dependencies. |
| `payments-api` / `payments-gitops` | Squad: source and tests, plus deployment configuration and promoted artifact references. |

Template changes are reviewed separately from a squad's request. Ops actions against existing stacks belong to authorized API requests, not arbitrary manifest changes or direct runner access.

## Current capability and planned experience

Generic Backstage scaffolding and Git delivery can be integrated with the existing IaCStack API today using your own templates. The dedicated IaC Stack Backstage plugin, including fleet visibility and authorized Day 2 or approval actions, is **a proposal**, not a published v0.5.0 feature. See [RFC-004](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/rfc-004-backstage-integration.md).

## Trade-offs

- **Advantage:** discoverable, reusable capabilities and a consistent developer experience without direct cloud permissions.
- **Cost:** maintain the template catalog, authorization boundaries, ownership mapping and feedback integration. The portal must not become a second infrastructure controller.
- **When to adopt:** start with a template that generates a PR, then add richer visibility and authorized operations as the platform matures.

## Go deeper

[GitOps delivery]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Platform engineering concepts]({{< relref "/docs/concepts/platform-engineering" >}}) · [IaCStack API]({{< relref "/docs/reference/iacstack-api" >}}) · [Approval and permissions]({{< relref "/docs/operations/approval" >}}) · [Policy Gate documentation](https://policygate.iacstack.io/)

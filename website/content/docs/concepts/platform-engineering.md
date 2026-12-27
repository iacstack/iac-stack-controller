---
title: Platform Engineering integration
description: Compose the controller with IDPs, GitOps and self-service interfaces.
weight: 20
---

IaC Stack Controller can be a lifecycle component of an Internal Developer Platform. This architecture is conceptual: no native Backstage plugin or portal is bundled.

![Platform Engineering integration]({{< site-asset "diagrams/platform-engineering.svg" >}})

| Layer | Responsibility |
| --- | --- |
| Experience | Backstage Software Templates, IDP, CLI or API clients generate intent |
| Delivery | Git pull request plus Argo CD/Flux or authorized API service |
| Lifecycle | IaCStack and controller reconcile and report status |
| Execution | Argo Workflows or Tekton Pipelines, runner, policy and approval |
| Infrastructure | Terraform/OpenTofu providers and existing backend |

## A Golden Path

A platform team offers a compute capability. A developer chooses approved inputs in a self-service form. A Backstage Software Template implemented by your team renders an IaCStack manifest into Git and opens a PR. Argo CD or Flux syncs after merge. A registered governed workflow plans infrastructure; a portal can read status via a scoped Kubernetes client. Git acceptance and plan approval remain distinct.

Expose only approved aliases and inputs. Use RBAC and admission policy to constrain namespaces, sources, workflows and inputs. Use workload identity, tenant isolation and restricted artifact access. Do not allow portal users to modify trusted WorkflowTemplates or write controller-owned status. State ownership and deletion must be explicit.

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

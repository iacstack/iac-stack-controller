---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

Choose one guide and follow it through cleanup. Both previews use managed manual approval and await validation in a clean environment. Review the plain-text plan in your terminal and decide whether the workflow may proceed.

- **[Kind quickstart · no AWS]({{< relref "/docs/getting-started/quickstart" >}})** — create a ConfigMap with OpenTofu in a disposable local cluster. Use kubectl to review and decide.
- **[EKS quickstart · AWS]({{< relref "/docs/eks-labs" >}})** — create a security group with Terraform on an existing EKS cluster. Use a disposable AWS account, broad runner permissions, the plugin and HTTPS access to Argo Server. AWS charges apply.

Approval applies to the reviewed plan. Before changing the resource, the runner still needs controller authorization and a successful claim.

## Configuration and next steps

[Install with Helm]({{< relref "/docs/getting-started/helm" >}}) · [Approval and permissions]({{< relref "/docs/operations/approval" >}})

After understanding approval, compare [Direct, OPA and drift]({{< relref "/docs/labs" >}}), [periodic reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).

For platform administration, see [identity and RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [architecture]({{< relref "/docs/architecture" >}}) and [workflow registration]({{< relref "/docs/tutorials/create-workflow" >}}).

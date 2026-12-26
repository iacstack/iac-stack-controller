---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

**v0.8.0 candidate.** Wait for qualification and release assets.

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.8.0 plugin, chart and runner together.

1. **[Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — Create a ServiceAccount with OpenTofu in a test cluster you already have.
2. **[Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}})** — Create a disposable local cluster and the same ServiceAccount without an AWS account.
3. **[EKS sandbox]({{< relref "/docs/eks-labs" >}})** — Create a security group using Terraform and Pod Identity. Use a disposable AWS account. The scoped EC2 policy awaits EKS validation. Charges apply.

Approval applies to the reviewed plan. Before changing the resource, the runner still needs controller authorization and a successful claim.

**Experimental Tekton quickstarts** · [Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Configuration and next steps

[Install with Helm]({{< relref "/docs/getting-started/helm" >}}) · [Approval and permissions]({{< relref "/docs/operations/approval" >}})

After understanding approval, compare [Direct, OPA and drift]({{< relref "/docs/labs" >}}), [periodic reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).

For platform administration, see [identity and RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [architecture]({{< relref "/docs/architecture" >}}) and [workflow registration]({{< relref "/docs/tutorials/create-workflow" >}}).

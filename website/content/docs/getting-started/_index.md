---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

**Recommended path:** [Manual approval quickstart]({{< relref "/docs/getting-started/manual-quickstart" >}}). This page preserves the existing procedure; do not substitute the gate or versions without qualification.


## Learn the approval lifecycle first

Understand how intent becomes a reviewed change: request, plan, review, approve or reject, apply and verify. Human approval does not replace the technical claim.

### 1. Choose an environment

| Environment | Setup | Approval exercise |
| --- | --- | --- |
| Kind, no AWS | [Local cluster]({{< relref "/docs/getting-started/quickstart" >}}) | [Manual approval]({{< relref "/docs/getting-started/quickstart" >}}#review) |
| Sandbox EKS | [EKS setup]({{< relref "/docs/eks-labs" >}}) | [EKS manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}) |
| Existing Kubernetes | [Helm installation]({{< relref "/docs/getting-started/helm" >}}) | [Approval configuration]({{< relref "/docs/operations/approval" >}}) |

Current executable examples still include direct bootstrap and legacy gates. A managed manual-first provisioning path depends on newly qualified manifests. Check each recipe's versions and limitations; do not mix runners and controllers.

### 2. Follow the execution

Use the [operator CLI]({{< relref "/docs/reference/operator-cli" >}}) to inspect status, steps and logs. For managed approval, review the exact artifact and use its plan ID. For a legacy gate, follow the recipe-specific procedure.

### 3. Explore other capabilities

After understanding approval, compare [Direct, OPA and drift]({{< relref "/docs/labs" >}}), [periodic reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).

For platform administration, see [identity and RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [architecture]({{< relref "/docs/architecture" >}}) and [workflow registration]({{< relref "/docs/tutorials/create-workflow" >}}).

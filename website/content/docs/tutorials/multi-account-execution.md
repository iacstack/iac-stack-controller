---
title: Multi-account execution
description: Compare a central execution cluster with one per account, including access, state, and operations.
weight: 5
---

**Reference architecture.** Consider Purchases and Billing in separate AWS accounts at the same environment tier. The choice is where IaC Stack and Argo Workflows run, not where Terraform stores state. In either model, each stack retains ownership of its state with an explicit backend and key, and locking where supported.

## Model A: centralized execution

```text
Operators → SSO / central Argo Server
Platform account · central EKS
  IaC Stack → Argo Workflows → runners
    Purchases runner → Purchases role → Purchases AWS APIs
    Billing runner   → Billing role   → Billing AWS APIs
```

There is one execution cluster in this design. Purchases and Billing can still have their own application clusters; IaC Stack does not need to run there to manage resources through AWS APIs. If a workflow also operates **inside** a remote cluster, for example through the Kubernetes or Helm provider, it needs network access to that cluster's Kubernetes API and authorization there. An AWS role does not grant this automatically.

Use a workload identity and a least-privilege target role for each domain's runner ServiceAccount. On AWS, one option is [EKS Pod Identity with target roles](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-assign-target-role.html), which uses AWS STS to assume the role in the target account. The platform owns and protects the domain-to-identity-to-account mapping; requesters don't choose arbitrary role ARNs. Verify the effective account before plan and apply. Configure and test backend and provider access separately; neither implies the other.

## Model B: distributed execution

```text
Operators → same IdP → two Argo Servers, if the UI is used

Purchases account · Purchases EKS
  IaC Stack → Argo Workflows → runner → local Purchases role

Billing account · Billing EKS
  IaC Stack → Argo Workflows → runner → local Billing role
```

Each account owns its execution cluster, installations, and workload identity. A shared, version-pinned Git catalog can supply templates and policies, with changes promoted independently across clusters.

If both installations expose the UI, each Argo Server has its own endpoint and OIDC callback. Both can use the same corporate identity provider and groups, but each cluster maps groups to local ServiceAccounts and permissions. For example, separate viewing and approval groups by domain. The UI is optional: a portal can provide one entry point or aggregate status, but it does not turn separate Argo Servers into a native federated UI or replace authorization at the destination. See [Argo SSO and RBAC](https://argoproj.github.io/argo-workflows/argo-server-sso/) and the [upstream multi-cluster UI discussion](https://github.com/argoproj/argo-workflows/issues/4684).

## How to choose

| Criterion | Central cluster | One cluster per account |
| --- | --- | --- |
| Operations | One installation and, if used, one UI; one place to upgrade. | More installations, endpoints, and upgrades; a shared catalog reduces duplication. |
| Failures and isolation | A central executor outage can affect all domains; cross-account trust needs careful design. | A Purchases executor outage does not by itself stop Billing; each account has more autonomy. |
| Permissions | Trust and target roles per domain, with controls on where workflows run and which identity they use. | Account-local workload identities and cluster-local RBAC; one IdP avoids duplicate user accounts. |
| Fits best | One team operates the platform and isolation requirements allow a shared executor. | Domains need runtime isolation, independent ownership, or different upgrade schedules. |

Outside AWS, the principle is **delegating access to the workload identity at the target scope**, not reproducing `AssumeRole`. On Azure, for example, assign Azure RBAC to a workload identity at the [target subscription or resource group](https://learn.microsoft.com/azure/role-based-access-control/role-assignments), subject to tenant boundaries. On Google Cloud, use [Workload Identity Federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation) with direct IAM access to target project resources or service account impersonation, depending on the design.

Before adoption, prove in a sandbox that Purchases cannot operate or read Billing's state, and vice versa. Test who can view or approve a run and what happens when an executor is unavailable. Choose the topology based on security and operational boundaries, not on the number of URLs.

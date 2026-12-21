---
title: Multi-account execution
description: Compare a central execution cluster with one per account, including access, state, and operations.
weight: 5
---

**Reference architecture.** This example uses one domain with two AWS accounts: Production and Non-production. The same pattern can be repeated for Domain 1, Domain 2, and so on when they own separate accounts. The choice is where IaC Stack and Argo Workflows run, not where Terraform stores state. In either model, each stack retains ownership of its state with an explicit backend and key, and locking where supported.

[![Comparison: a central Git repository feeds either one execution EKS cluster using separate roles in the Production and Non-production accounts or two execution EKS clusters using local roles.](/media/iac-stack-multi-account-en.svg)](/media/iac-stack-multi-account-en.svg)

[Open full-size diagram](/media/iac-stack-multi-account-en.svg). In both models, use a shared Git catalog but pin workflow and policy revisions per environment. Promote to Non-production first; a catalog merge does not need to change Production.

## Model A: centralized execution

There is one execution cluster in this design. Production and Non-production can still have their own application clusters; IaC Stack does not need to run there to manage resources through AWS APIs. If a workflow also operates **inside** a remote cluster, for example through the Kubernetes or Helm provider, it needs network access to that cluster's Kubernetes API and authorization there. An AWS role does not grant this automatically.

Use a workload identity and a least-privilege target role for each target account's runner ServiceAccount. On AWS, one option is [EKS Pod Identity with target roles](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-assign-target-role.html), which uses AWS STS to assume the role in the target account. The platform owns and protects the environment-to-identity-to-account mapping; requesters don't choose arbitrary role ARNs. Verify the effective account before plan and apply. Configure and test backend and provider access separately; neither implies the other.

## Model B: distributed execution

Each account owns its execution cluster, installations, and workload identity. A shared, version-pinned Git catalog can supply templates and policies, with changes promoted independently across clusters.

If both installations expose the UI, each Argo Server has its own endpoint and OIDC callback. Both can use the same corporate identity provider and groups, but each cluster maps groups to local ServiceAccounts and permissions. For example, separate viewing and approval groups by environment. The UI is optional: a portal can provide one entry point or aggregate status, but it does not turn separate Argo Servers into a native federated UI or replace authorization at the destination. See [Argo SSO and RBAC](https://argoproj.github.io/argo-workflows/argo-server-sso/) and the [upstream multi-cluster UI discussion](https://github.com/argoproj/argo-workflows/issues/4684).

## How to choose

| Criterion | Central cluster | One cluster per account |
| --- | --- | --- |
| Operations | One installation and, if used, one UI; one place to upgrade. | More installations, endpoints, and upgrades; a shared catalog reduces duplication. |
| Failures and isolation | A central executor outage can affect all domains; cross-account trust needs careful design. | A Non-production executor outage does not by itself stop Production; each account has more autonomy. |
| Permissions | Trust and target roles per environment, with controls on where workflows run and which identity they use. | Account-local workload identities and cluster-local RBAC; one IdP avoids duplicate user accounts. |
| Fits best | One team operates the platform and isolation requirements allow a shared executor. | Domains need runtime isolation, independent ownership, or different upgrade schedules. |

Outside AWS, the principle is **delegating access to the workload identity at the target scope**, not reproducing `AssumeRole`. On Azure, for example, assign Azure RBAC to a workload identity at the [target subscription or resource group](https://learn.microsoft.com/azure/role-based-access-control/role-assignments), subject to tenant boundaries. On Google Cloud, use [Workload Identity Federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation) with direct IAM access to target project resources or service account impersonation, depending on the design.

Before adoption, prove in a sandbox that Non-production cannot operate or read Production's state, and vice versa. Test who can view or approve a run and what happens when an executor is unavailable. Choose the topology based on security and operational boundaries, not on the number of URLs.

---
title: Terraform / OpenTofu
description: Govern the infrastructure lifecycle from Git to plan, approval, apply, verification and drift.
weight: 10
---

Use this pattern when you already manage infrastructure with Terraform or OpenTofu, but want a common request and reconciliation model for different squads and environments. Existing modules, providers, and state backends remain in use.

[![Terraform / OpenTofu reference architecture: Git intent, IaC Stack Controller, governed execution, state, and target resources.]({{< site-asset "media/reference-architectures/04-terraform-opentofu.en.svg" >}})]({{< site-asset "media/reference-architectures/04-terraform-opentofu.en.svg" >}})

## How the architecture works

1. A squad opens a pull request with an `IaCStack`, selecting an approved module revision, inputs and workflow alias. Argo CD can deliver the merged manifest to Kubernetes.
2. IaC Stack Controller reconciles the intent and creates an Argo Workflow referencing the template mapped to that alias. The workflow's runner uses the identity, backend and target configured for that environment.
3. Terraform or OpenTofu prepares a plan. An optional [IaC Policy Gate](https://policygate.iacstack.io/) evaluates the plan: Allow, RequireApproval or Deny. A protected workflow verifies policy and approval, obtains technical authorization and the attempt-bound claim, then applies the saved plan.
4. The workflow verifies the result and reports it through the [execution contract]({{< relref "/docs/reference/execution-contract" >}}). IaC Stack records status and can trigger later drift checks. A no-change result does not require an apply.

A merge records the desired revision. Argo CD sync delivers it to Kubernetes. To confirm provisioning, inspect the stack status and the functional result for that revision.

## Example repository boundaries

| Repository | Owner and contents |
| --- | --- |
| `iac-modules` | Platform or module team: versioned Terraform/OpenTofu modules. |
| `platform-config` | Platform team: workflow aliases, runner identities, deployment templates and governance configuration. |
| `infra-gitops` | Squad: `uat/` and `prd/` IaCStack declarations, selecting approved revisions. |

Pin revisions and promote changes between environments using reviewed PRs; don't copy credentials, the plan, or state into Git. The backend and provider access must be scoped independently, and a state target must have a single writer. [Workload identity and permissions]({{< relref "/docs/operations/rbac-identity" >}}) explains the boundary between Argo execution and cloud access.

## Trade-offs

- **Advantage:** teams retain their modules and backend while gaining a common Kubernetes API, execution status, evidence, and policy paths.
- **Cost:** the platform must maintain runner images, the workflow contract, credentials and state isolation. Policy enforcement depends on the configured workflow, not on installing the controller alone.
- **When to adapt:** use a report-only workflow if the goal is fleet-wide preview; don't assume the controller has a native plan-only mode.

## Go deeper

[GitOps delivery]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Bring your existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Integrate IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) · [Observability]({{< relref "/docs/operations/observability" >}}) · [Policy Gate documentation](https://policygate.iacstack.io/)

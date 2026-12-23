---
title: Choosing an IaC controller
description: Compare workflow ownership and brownfield adoption across Kubernetes IaC controllers.
weight: 30
---

IaC Stack Controller bridges existing Terraform/OpenTofu automation and Kubernetes-native infrastructure lifecycle management. The goal is to modernize orchestration without requiring teams to replace existing modules, state, scripts, policy or operational processes. The distinguishing choice is **workflow ownership**, not the mere existence of a Kubernetes controller.

## Compare the execution models

| Dimension | IaC Stack Controller | Tofu Controller | Burrito |
| --- | --- | --- | --- |
| Primary focus | API-first lifecycle with user-defined execution | GitOps reconciliation of OpenTofu/Terraform for Flux | Kubernetes Terraform automation, drift and PR/MR workflows |
| Execution unit | Registered Argo WorkflowTemplate, selected per stack | Terraform resource and runner pods, managed by the controller | TerraformRepository, TerraformLayer and runner pods |
| Customization | Team defines workflow stages, images, policy, approval and backend; reports through the execution contract | Configurable runners, plan/apply options, approvals and Flux sources | Configurable runner pod spec, remediation and PR/MR workflow |
| Existing automation | Adapt existing pipeline logic to Argo and the contract; preserve state ownership and validate handoff | Adopt existing IaC through its GitOps reconciliation model | Configure repositories/layers and runner automation |
| Trade-off | Requires maintaining Argo Workflows and a trustworthy contract-compatible pipeline | Strong fit when adopting Flux's model and runner lifecycle | Strong fit for repository and pull-request-driven Terraform operations |

Each project offers customization and drift-related features. This is not a benchmark, exhaustive feature matrix or claim that alternatives cannot implement equivalent integrations. For IaC Stack Controller, the current validated engines are Terraform/OpenTofu with Argo; other integrations are not yet supported.

## Why choose workflow ownership?

An enterprise may already use private module registries, S3 state, custom authentication, security scanning, OPA policy, a ticket approval process and cost reporting. Move the relevant steps into a trusted WorkflowTemplate, register it as an alias, and select it through the IaCStack API. The platform team retains responsibility for identity, backend locking, validation, exact plan integrity and infrastructure changes. The controller coordinates lifecycle and status rather than prescribing an enterprise pipeline.

Choose the approach that fits your platform's operational model. IaC Stack Controller is pre-1.0. Use the [Kubernetes installation guide]({{< relref "/docs/getting-started/helm" >}}) for a pilot; a [local quickstart]({{< relref "/docs/getting-started/quickstart" >}}) is also available. Review the [release notes](https://github.com/iacstack/iac-stack-controller/releases/latest) for version-specific qualification and validate the requirements of your environment.

References: [Tofu Controller](https://flux-iac.github.io/tofu-controller/), [runner customization](https://flux-iac.github.io/tofu-controller/use-tf-controller/provision-resources-with-customized-runner-pods/), [Burrito getting started](https://docs.burrito.tf/latest/getting-started/), [Burrito runner customization](https://docs.burrito.tf/v0.12.0/user-guide/override-runner/), [Burrito PR/MR workflow](https://docs.burrito.tf/latest/guides/pr-mr-workflow/).

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}})

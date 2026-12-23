---
title: Centralized GitOps
description: A single management cluster for governed infrastructure changes and application delivery.
weight: 10
---

A platform team can operate a single management cluster and manage separate workload environments from it. For example, Cards and Payments squads declare infrastructure for UAT and PRD without each team maintaining its own controllers or execution platform.

[![Centralized GitOps with separate infrastructure and application paths]({{< site-asset "media/reference-architectures/01-platform-centralized.en.svg" >}})]({{< site-asset "media/reference-architectures/01-platform-centralized.en.svg" >}})

RDS and S3 are illustrative AWS services; the topology is not tied to a cloud provider.

## From request to running application

1. A squad submits a pull request to the infrastructure GitOps repository, defining the desired `IaCStack`, module version, inputs, and registered workflow alias. CI validates the declaration; review and merge record the accepted change in Git.
2. Argo CD reads the merged declaration and syncs it to the management cluster. IaC Stack Controller observes the resource and coordinates the execution with Argo Workflows.
3. The workflow resolves the module and target identity, plans the infrastructure change, evaluates policy or approval, applies when authorized, and reports the result. A workflow runner accesses only the designated environment and backend. For automated policy decisions, use [IaC Policy Gate](https://policygate.iacstack.io/).
4. In parallel, application code goes through its own CI: tests, build, and publication of a versioned image to an OCI registry. The CI pipeline or release automation opens a PR to the application GitOps repository with the published image digest.
5. When the required infrastructure is ready and connection details or secrets are available, promote the application manifest. Argo CD synchronizes the deployment to the selected workload cluster; the workload pulls the image from the registry. Check pod readiness and exercise the service endpoint in that environment before promoting the same digest to production.

Merging a PR, syncing an Argo CD Application and approving an infrastructure plan are separate events. The platform can enforce readiness before promoting the application; the controller does not implicitly sequence unrelated application deployments.

## Repository organization

One possible layout:

```text
platform-config/         # platform team: aliases, workflows, policies
iac-modules/             # platform team: versioned reusable modules
infra-gitops/            # squad requests, platform/governance review
  cards/uat/
  cards/prd/
  payments/uat/
  payments/prd/
cards-api/               # application team: code, test, build
apps-gitops/             # environment manifests and release promotion
  cards/uat/
  cards/prd/
  payments/uat/
  payments/prd/
```

The paths are examples. Define reviewers and allowed targets by team and environment; pin module and workflow versions. Keep Terraform/OpenTofu state in an explicit backend and use managed secret references instead of committing credentials. CI need not access the production Kubernetes API to change a release version in Git.

## Trade-offs

| Benefits | Points of attention |
| --- | --- |
| One place to upgrade the controllers, maintain workflows, and observe executions. | A management-cluster outage affects the shared change and deployment paths. |
| Reusable policies and standard review rules for multiple squads. | Cross-account or cross-project access requires tightly scoped identities, network connectivity and trust. |
| Clear Git history for infrastructure requests and deployment decisions. | Central execution capacity needs monitoring; namespaces alone are not cloud or state isolation. |

Use an [AppProject](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/) to constrain Argo CD destinations and repositories. Keep runner identities, state ownership and workload-cluster permissions separate.

## Explore the integration

[Sync an IaCStack from Git]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Multi-account execution]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}) · [Policy Gate integration]({{< relref "/docs/tutorials/policy-gate" >}}) · [Fleet dashboard]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

For further design context, see Argo CD's [repository best practices](https://argo-cd.readthedocs.io/en/stable/user-guide/best_practices/) and the AWS reference for [provisioning and bootstrapping clusters with GitOps](https://aws.amazon.com/blogs/containers/gitops-model-for-provisioning-and-bootstrapping-amazon-eks-clusters-using-crossplane-and-argo-cd/). Those examples use their own infrastructure tools; this design applies similar principles to IaC Stack.

The [Meta CNCF case study](https://www.cncf.io/case-studies/meta/) documents a related separation of Terraform-managed infrastructure from Argo-based application delivery at scale.

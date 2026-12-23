---
title: Hub-and-Spoke
description: Centralize cluster provisioning and delegate day-to-day execution to each domain.
weight: 20
---

Hub-and-Spoke separates the lifecycle of the platform foundation from daily workload operations. The Hub provisions and prepares Spokes; each Spoke has its own management cluster and workload targets for a domain such as Cards or Payments.

[![A management Hub provisions domain Spokes with local Argo CD and IaC Stack execution]({{< site-asset "media/reference-architectures/02-platform-hub-spoke.en.svg" >}})]({{< site-asset "media/reference-architectures/02-platform-hub-spoke.en.svg" >}})

RDS and S3 are illustrative AWS services; the topology is not tied to a cloud provider.

## From request to running application

1. The platform team reviews a PR requesting a new domain or environment in its central Git repository. The Hub's Argo CD syncs `IaCStack` declarations to the Hub cluster.
2. IaC Stack creates an Argo Workflow from the registered template. Its runner provisions the required network, cluster foundation and identities. The workflow applies the configured policy and approval before changing resources. [IaC Policy Gate](https://policygate.iacstack.io/) can evaluate provisioning plans before apply.
3. An explicit bootstrap process registers the provisioned cluster, installs and configures Argo CD, IaC Stack, Argo Workflows, and required security and observability components. The Hub itself needs an existing or separately bootstrapped cluster; a newly created cluster needs working connectivity and credentials before it becomes a delivery target.
4. Once a Spoke is ready, the domain team commits its own infrastructure intents and application manifests. The Spoke's Argo CD syncs local declarations, IaC Stack coordinates local infrastructure workflows, and the domain-specific runner provisions application resources such as databases and storage.
5. The application's CI tests and builds the image, publishes it to an OCI registry, and opens a PR pinning the image digest in the domain's GitOps repository. Domain reviewers merge the promotion once the resources and secret references are ready. The Spoke’s Argo CD syncs the manifest to the workload cluster. Check pod readiness and call the application endpoint there.

Cluster registration, installation and handoff between Hub and Spoke belong to the platform's bootstrap workflow. They are not automatic behavior of IaC Stack Controller.

## Repository organization

```text
platform-config/           # platform team
  hub/                     # foundational IaCStack declarations
  blueprints/              # versioned cluster bootstrap
  workflows/               # protected reference templates
  policies/
cards-gitops/              # Cards domain
  uat/infra/
  uat/apps/
  prd/infra/
  prd/apps/
payments-gitops/           # Payments domain; same pattern
cards-api/                 # source and CI for a workload
```

Publish cluster modules and bootstrap versions separately from domain changes. The Hub team owns the cluster lifecycle; the domain team owns its declarations and application releases within approved boundaries. For repository discovery, the platform may create Argo CD Applications from registered clusters and domain paths, for example using ApplicationSets.

## Trade-offs

| Benefits | Points of attention |
| --- | --- |
| A repeatable foundation for adding domains and clusters. | Bootstrap and registration need a recoverable handoff with a clear owner. |
| An existing Spoke can continue local operation even if the Hub is unavailable, assuming its dependencies remain reachable. | Each Spoke adds controllers, upgrades, and monitoring needed for local operations. |
| Account- or domain-local execution identities reduce the blast radius of ordinary workload changes. | Cross-domain dependencies require explicit contracts, and shared standards need versioned promotion. |

Avoid double ownership: the Hub may own a workload cluster's lifecycle, while the Spoke owns particular workloads and infrastructure inside its domain. Do not let both controllers manage the same Terraform state or resource. Define the lifecycle policy and review deletion of a domain separately.

## Explore the integration

[Multi-account execution]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [Register a workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}) · [Policy Gate integration]({{< relref "/docs/tutorials/policy-gate" >}}) · [Observability]({{< relref "/docs/operations/observability" >}}).

The AWS [multi-cluster GitOps reference architecture](https://aws.amazon.com/blogs/containers/part-1-build-multi-cluster-gitops-using-amazon-eks-flux-cd-and-crossplane/) illustrates the same management and workload separation, using Flux and Crossplane. Its companion [application onboarding](https://aws.amazon.com/blogs/containers/part-3-multi-cluster-gitops-application-onboarding/) discusses the handoff to domain teams. The diagram here is an IaC Stack-based alternative, not an assertion that the example organizations use this product.

The [Galaxy FinX CNCF case study](https://www.cncf.io/case-studies/galaxy-finx/) is a further example of combining Terraform and Argo CD for automated cluster bootstrap at scale.

---
title: Distributed by domain
description: Independent management clusters with versioned platform standards.
weight: 30
---

In a distributed platform, each domain owns the execution cluster and delivery process for its environments. A central platform team publishes shared modules, workflow templates, policies and Golden Paths. No shared management cluster is required in the runtime path of every domain change.

[![Distributed platform with shared standards and independent Cards and Payments execution domains]({{< site-asset "media/reference-architectures/03-platform-distributed.en.svg" >}})]({{< site-asset "media/reference-architectures/03-platform-distributed.en.svg" >}})

RDS and S3 are illustrative AWS services; the topology is not tied to a cloud provider.

## From request to running application

1. The platform publishes reviewed versions of modules, runners, workflow and policy templates. Each domain promotes the approved versions into its own environments on its own schedule.
2. The Cards squad requests a database or storage change with a PR in its infrastructure repository. The domain's CI validates and its reviewers approve the declaration. Argo CD in that domain synchronizes the `IaCStack` to a domain-controlled cluster.
3. IaC Stack coordinates an execution with its local Argo Workflows installation. The workflow evaluates the target, plan and approval, applies only when authorized, then verifies the outcome. [IaC Policy Gate](https://policygate.iacstack.io/) helps apply common policies across those independent installations.
4. Application CI tests the code and publishes the image to an OCI registry. A PR in the domain’s application GitOps repository pins the digest for UAT. Once infrastructure and connection references are ready, merge the PR. The domain’s Argo CD syncs the Deployment and the workload pulls that digest.
5. Check pod readiness and call the service endpoint in UAT. Promote the tested digest to production through a separate PR. Operators monitor infrastructure and application outcomes and can optionally aggregate metrics across domains; this does not replace the identity and authorization of each destination.

The Payments domain follows the same flow independently. A controller only observes the Kubernetes API of its own installation; remote cloud operations are performed by the workflow with the target's authorized identity, not by inspecting another cluster's stacks.

## Repository organization

```text
iac-modules/               # platform: promoted versions
workflow-catalog/          # platform: workflow and policy versions
golden-paths/              # platform: scaffolding and manifests
cards-infra/               # Cards: IaCStack requests by environment
  uat/
  prd/
cards-apps/                # Cards: deployment manifests
  uat/
  prd/
cards-api/                 # Cards: source and CI
payments-infra/            # Payments: independent requests
payments-apps/             # Payments: independent release history
```

Domain owners consume approved standards rather than tracking an unreviewed shared branch. Repository permissions, target identities and backends are independent across domain or environment boundaries. You can use one management installation per domain or per account according to the isolation you require.

## Trade-offs

| Benefits | Points of attention |
| --- | --- |
| A failure in an executor in one domain does not directly stop other domains from executing changes. | More installations need upgrades, monitoring and version compatibility management. |
| Different teams can own operational decisions and promotion schedules. | Without a shared catalog and tested promotion process, environments can diverge from the platform standard. |
| Target identities and state are easier to scope to an owned environment. | Common policies and reporting require discipline across independent control planes; aggregate views do not confer cross-domain permissions. |

This model is useful when domains have different compliance boundaries, infrastructure ownership or rollout cadence. Start with a small, versioned platform catalog and explicit promotion rules rather than cloning and manually editing the same workflows in every domain.

## Explore the integration

[Multi-account execution]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [RBAC and identity]({{< relref "/docs/operations/rbac-identity" >}}) · [Keep workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}) · [Policy Gate integration]({{< relref "/docs/tutorials/policy-gate" >}}) · [Fleet dashboard]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

For more design context, [Spotify's declarative infrastructure architecture](https://engineering.atspotify.com/2023/5/fleet-management-at-spotify-part-2-the-path-to-declarative-infrastructure) illustrates dedicated infrastructure clusters, shared standards and repository-level identity. This is an architectural inspiration, not a claim that Spotify uses IaC Stack.

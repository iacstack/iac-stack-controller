---
title: Workflow tutorials
description: Explore five pipelines, from direct apply to policy, security, and cost review.
weight: 40
---

Start with the Helm quickstart. Direct apply, manual approval and OPA use IaCStack and a registered workflow alias. Checkov and Infracost are plan-only labs with optional reusable Argo analysis steps; neither requires an AWS account or creates cloud resources.

- [Direct apply]({{< relref "/docs/tutorials/direct-apply" >}})
- [Manual approval]({{< relref "/docs/tutorials/manual-approval" >}})
- [OPA governance]({{< relref "/docs/tutorials/opa-governance" >}})
- [Checkov security review]({{< relref "/docs/tutorials/checkov-security-review" >}})
- [Infracost review]({{< relref "/docs/tutorials/infracost-review" >}})

Start with direct apply in Kind. Use [consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}) for a multi-step OPA/approval lab using release runners and the Helm chart, without the development harness. The original manual approval and OPA harness exercises remain available for deeper regression testing. Checkov and Infracost offer plan-only exercises and reusable Argo analysis templates.

[Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

## Build your own integration

- [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) — register a new alias and run a second stack.
- [Build a custom runner image]({{< relref "/docs/tutorials/custom-runner" >}}) — add tools or bring your own base image.
- [Execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}) — commands, transport and authorization.

## Release-based and integration guides

- [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}})
- [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}})
- [Migrate a GitHub Actions pipeline]({{< relref "/docs/tutorials/migrate-github-actions" >}})
- [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}})

## Where to run the examples

The same IaCStack/Argo tutorials work conceptually on an existing Kubernetes sandbox using [Install with Helm]({{< relref "/docs/getting-started/helm" >}}). Kind is the reproducible local path, not a dependency. See [EKS integration example]({{< relref "/docs/getting-started/eks" >}}) for AWS-specific prerequisites. Actual cross-distribution acceptance is pending.

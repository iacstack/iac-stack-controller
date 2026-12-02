---
title: Documentation
type: docs
weight: 1
---

IaC Stack Controller tracks the lifecycle of stacks declared in Kubernetes. Each `IaCStack` selects the workflow that Argo runs.

## Where to start

- **New to the controller?** [Start with Kind]({{< relref "/docs/getting-started/quickstart" >}}). Run direct apply, approval, OPA and drift locally with ConfigMaps. No AWS account is needed.
- **Already have a sandbox EKS cluster?** [Open the EKS labs]({{< relref "/docs/eks-labs" >}}). Run Terraform with Pod Identity and S3, then verify the result in AWS.
- **Just installing on an existing Kubernetes cluster?** Use [the Helm installation guide]({{< relref "/docs/getting-started/helm" >}}).

## Explore the documentation

- [What is IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) introduces the product and the role of the controller.
- [Get started]({{< relref "/docs/getting-started" >}}) explains the installation paths and the first stack.
- [Concepts]({{< relref "/docs/concepts" >}}) explains why to adopt the controller and where GitOps fits.
- [How it works]({{< relref "/docs/how-it-works" >}}) follows an intent from declaration to reconciliation.
- [Tutorials]({{< relref "/docs/tutorials" >}}) covers advanced examples, workflow customization and integration guides.
- [Architecture]({{< relref "/docs/architecture" >}}) explains the responsibilities of the controller, adapter and runner.
- [Operations]({{< relref "/docs/operations" >}}) covers lifecycle, state and troubleshooting.
- [Reference]({{< relref "/docs/reference" >}}) links to the API and execution contract.

## Platform and workflow authors

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) · [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Migrate GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) · [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}) · [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}})

---
title: Documentation
type: docs
weight: 1
---

IaC Stack Controller manages infrastructure expressed as Kubernetes `IaCStack` resources. Argo Workflows orchestrates the pipeline selected by each stack.

## Your learning path

1. Understand the product and its boundaries.
2. Install it and reconcile your first stack.
3. Explore direct apply, approval and governance examples.
4. [Create your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) and [build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}).
5. [Adopt an existing pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}) using the [execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}).

## Explore the documentation

- [What is IaC Stack?]({{< relref "/docs/what-is-iacstack" >}}) introduces the product and the role of the controller.
- [Get started]({{< relref "/docs/getting-started" >}}) explains the installation paths and the first stack.
- [Concepts]({{< relref "/docs/concepts" >}}) explains why to adopt the controller and where GitOps fits.
- [How it works]({{< relref "/docs/how-it-works" >}}) follows an intent from declaration to reconciliation.
- [Tutorials]({{< relref "/docs/tutorials" >}}) covers three core scenarios and additional integration guides.
- [Architecture]({{< relref "/docs/architecture" >}}) explains the responsibilities of the controller, adapter and runner.
- [Operations]({{< relref "/docs/operations" >}}) covers lifecycle, state and troubleshooting.
- [Reference]({{< relref "/docs/reference" >}}) links to the API and execution contract.

## Platform and workflow authors

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Platform Engineering integration]({{< relref "/docs/concepts/platform-engineering" >}}) · [Build a pipeline from scratch]({{< relref "/docs/tutorials/build-pipeline" >}}) · [Migrate GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) · [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}) · [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}})

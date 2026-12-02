---
title: Integration and customization guides
linkTitle: Guides
description: Integration guides, custom runners, security and cost reviews.
weight: 30
---

If you have not run your first stack, [start in Kind]({{< relref "/docs/getting-started/quickstart" >}}). Come back here to adapt a pipeline, connect Git, or evaluate adoption.

| I want to… | Guide |
| --- | --- |
| **Change a workflow and see the difference in Argo** | [Add a step to the Kind workflow]({{< relref "/docs/tutorials/create-workflow" >}}) |
| **Deliver a declaration with GitOps** | [Sync an IaCStack in Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}) |
| **Reuse an existing pipeline** | [Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) or [migrate from GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) |
| **Build a multi-step pipeline** | [Design a WorkflowTemplate]({{< relref "/docs/tutorials/build-pipeline" >}}) and [pass the plan between pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}) |
| **Use my own tools and image** | [Build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) |
| **Customize reviews in Argo** | [Edit approval forms, labels, and reports]({{< relref "/docs/argo-customization" >}}) |
| **Understand the controller interface** | [Execution contract]({{< relref "/docs/reference/execution-contract" >}}) and [CLI reference]({{< relref "/docs/reference/execution-cli" >}}) |

## Try a specific task

- [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}): exercise governed outcomes with release artifacts.
- [Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}}) and [Infracost]({{< relref "/docs/tutorials/infracost-review" >}}): try security and cost analysis on a plan without running apply.
- [Kind regression suite]({{< relref "/docs/operations/kind-test-suite" >}}): validate the product from source.

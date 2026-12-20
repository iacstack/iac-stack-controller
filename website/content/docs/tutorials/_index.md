---
title: Integration and customization guides
linkTitle: Guides
description: Integrate Git, adapt workflows, and bring your own runner.
weight: 30
aliases: ["/guides/", "/docs/tutorials/consumer-examples/", "/docs/tutorials/checkov-security-review/", "/docs/tutorials/infracost-review/"]
---

If you have not run your first stack, [start in Kind]({{< relref "/docs/getting-started/quickstart" >}}). Come back here to adapt a pipeline, connect Git, or evaluate adoption.

| I want to… | Guide |
| --- | --- |
| **Define and run my own workflow** | [Create and register an Argo WorkflowTemplate]({{< relref "/docs/tutorials/create-workflow" >}}) |
| **Deliver a declaration with GitOps** | [Sync an IaCStack in Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}) |
| **Reuse an existing pipeline** | [Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) or [migrate from GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) |
| **Build a multi-step pipeline** | [Design a WorkflowTemplate]({{< relref "/docs/tutorials/build-pipeline" >}}) and [pass the plan between pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}) |
| **Use my own tools and image** | [Build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) |
| **Customize reviews in Argo** | [Edit approval forms, labels, and reports]({{< relref "/docs/argo-customization" >}}) |
| **Understand the controller interface** | [Execution contract]({{< relref "/docs/reference/execution-contract" >}}) and [CLI reference]({{< relref "/docs/reference/execution-cli" >}}) |

For automated validation, see the [Kind regression suite]({{< relref "/docs/operations/kind-test-suite" >}}).

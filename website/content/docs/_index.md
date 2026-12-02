---
title: Documentation
type: docs
weight: 1
---

The IaC Stack Controller adds reconciliation to Terraform and OpenTofu without prescribing how you plan, approve, or apply. Kubernetes holds the desired stack; the controller coordinates its lifecycle; your Argo workflow runs the pipeline you choose.

## Find your starting point

{{< reader-paths >}}

## Follow a path

- **First run:** [Create and update a ConfigMap in Kind]({{< relref "/docs/getting-started/quickstart" >}}). Then choose approval, OPA, or drift from the [lab catalog]({{< relref "/docs/labs" >}}).
- **Ready to customize:** [Create and register your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}), [sync a stack from Git]({{< relref "/docs/tutorials/sync-from-git" >}}), or [review the guides by task]({{< relref "/docs/tutorials" >}}).
- **Evaluating adoption:** Read [what the controller does]({{< relref "/docs/what-is-iacstack" >}}), [who owns each component]({{< relref "/docs/architecture" >}}), and the [supported execution models]({{< relref "/docs/concepts/choosing-a-controller" >}}). The project is early alpha.

[Install in an existing cluster]({{< relref "/docs/getting-started/helm" >}}) · [API and execution reference]({{< relref "/docs/reference" >}})

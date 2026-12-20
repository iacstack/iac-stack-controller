---
title: Documentation
type: docs
weight: 1
---

The IaC Stack Controller adds reconciliation to Terraform and OpenTofu without prescribing how you plan, approve, or apply. Kubernetes holds the desired stack; the controller coordinates its lifecycle; your Argo workflow runs the pipeline you choose.

## Find your starting point

{{< reader-paths >}}

## Follow a path

- **First run:** [Create and update a ConfigMap in Kind]({{< relref "/docs/getting-started/quickstart" >}}).
- **Your own workflow:** [Build and register a workflow with plan, approval, and apply]({{< relref "/docs/tutorials/create-workflow" >}}).
- **When you customize:** [Look up the execution contract and CLI]({{< relref "/docs/reference/execution-contract" >}}). For other scenarios, see the [lab catalog]({{< relref "/docs/labs" >}}).
- **Evaluating adoption:** Read [what the controller does]({{< relref "/docs/what-is-iacstack" >}}), [who owns each component]({{< relref "/docs/architecture" >}}), and the [supported execution models]({{< relref "/docs/concepts/choosing-a-controller" >}}). The project is pre-1.0.

[Install in an existing cluster]({{< relref "/docs/getting-started/helm" >}}) · [API and execution reference]({{< relref "/docs/reference" >}})

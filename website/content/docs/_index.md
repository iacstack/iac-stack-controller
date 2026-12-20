---
title: Documentation
type: docs
weight: 1
---

IaC Stack gives platform teams one Kubernetes workflow for requesting, approving, and tracking infrastructure changes. The stack declares what you want, the controller coordinates the run, and your Argo workflow executes with the tools, credentials, and state backend you choose.

## Find your starting point

{{< reader-paths >}}

## Follow a path

- **First run:** [Create your first ConfigMap in Kind]({{< relref "/docs/getting-started/quickstart" >}}). Then choose approval, OPA, or drift from the [lab catalog]({{< relref "/docs/labs" >}}).
- **From Git to GitOps:** [Sync an IaCStack in Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}).
- **Keep an existing pipeline:** [Bring your own workflow]({{< relref "/docs/tutorials/bring-your-own" >}}) and reuse your modules or scripts.
- **Ready to customize:** [Create and register your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}) or [review the guides by task]({{< relref "/docs/tutorials" >}}).
- **Evaluating adoption:** Read [what the controller does]({{< relref "/docs/what-is-iacstack" >}}), [who owns each component]({{< relref "/docs/architecture" >}}), and the [supported execution models]({{< relref "/docs/concepts/choosing-a-controller" >}}). The project is pre-1.0.

[Install in an existing cluster]({{< relref "/docs/getting-started/helm" >}}) · [API and execution reference]({{< relref "/docs/reference" >}})

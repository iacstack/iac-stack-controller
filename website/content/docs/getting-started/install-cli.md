---
title: Install kubectl iacstack
linkTitle: Install the CLI
description: Generate workflows for Argo or Tekton and review plans in your terminal.
weight: 11
---

Match the CLI to your guide. The CLI is a `kubectl` plugin. Installing it on your computer does not change your cluster.

## Install the CLI {#cli-091}

For another compatible version, change `VERSION` in the first command. Use the same terminal for all steps.

Open an empty directory with `kubectl` available. Choose the system that runs it. For WSL, select **Linux**. This example keeps the binary and license notices together. The path applies only to this shell.

{{< install-091 >}}

**Next:** [Your first Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}). If you already run 0.9.0, follow the [cluster upgrade steps]({{< relref "/docs/operations/helm-lifecycle#upgrade-091" >}}).

## Next steps {#plugin-related}

Choose a lab for [Kind or existing Kubernetes]({{< relref "/docs/getting-started/quickstart" >}}) or [EKS]({{< relref "/docs/eks-labs/s3" >}}). To build your own template, see how to [generate and validate a workflow]({{< relref "/docs/getting-started/generate" >}}).

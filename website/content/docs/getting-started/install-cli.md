---
title: Install kubectl iacstack
linkTitle: Install the CLI
description: Generate workflows for Argo or Tekton and review plans in your terminal.
weight: 11
---

The `kubectl iacstack` plugin generates workflows from reference templates and validates the IaC Stack contract. You can follow a run, read its plan and approve or reject changes without knowing Argo or Tekton syntax.

[Install the v0.9.0 CLI for Linux, Windows or macOS]({{< relref "/docs/platform-090/installation#cli" >}})

## Install v0.8.5 {#plugin-download}

With `kubectl` installed, open an empty directory and select your operating system. For WSL, choose **Linux**.

{{< plugin-install >}}

## Next steps {#plugin-related}

Choose a lab for [Kind or existing Kubernetes]({{< relref "/docs/getting-started/quickstart" >}}) or [EKS]({{< relref "/docs/eks-labs/s3" >}}). To build your own template, see how to [generate and validate a workflow]({{< relref "/docs/getting-started/generate" >}}).

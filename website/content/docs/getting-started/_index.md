---
title: Getting Started
no_list: true
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

- **[Installing the CLI]({{< relref "/docs/getting-started/install-cli" >}})** — use the v0.9.2 plugin.
- **[Installing the Controller]({{< relref "/docs/getting-started/helm" >}})** — install on Kubernetes. Each Quickstart includes its own installation.
- **[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}})** — deploy NGINX on Kind or an existing Kubernetes test cluster and correct drift.
- **[Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind" >}})** · v0.9.2: submit one request, follow two Stacks and correct drift on just one.
- **[Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}})** — use EKS Pod Identity to create a private S3 bucket in a sandbox account. AWS charges apply.
- **[Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure the NGINX page and repair a manual edit.

The example runners are optional. [Bring your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

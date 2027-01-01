---
title: Getting Started
no_list: true
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

Choose a lab before installing the CLI. Use the [v0.9.1 CLI]({{< relref "/docs/getting-started/install-cli#cli-091" >}}) for **Composition**. For **single-Stack NGINX** and the other labs below, follow the [v0.8.5 instructions]({{< relref "/docs/getting-started/install-cli#plugin-download" >}}). Keep the versions in separate shells.

- **[Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}})** — deploy NGINX on Kind or an existing Kubernetes test cluster and correct drift.
- **[Kind · Composition]({{< relref "/docs/getting-started/composition-kind" >}})** · v0.9.1: submit one request, follow two Stacks and correct drift on just one.
- **[EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}})** — use EKS Pod Identity to create a private S3 bucket in a sandbox account. AWS charges apply.
- **[Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure the NGINX page and repair a manual edit.
- **[Kind · Backstage]({{< relref "/docs/getting-started/backstage-kind" >}})** — request NGINX or HTTP Echo through a Golden Path with Terraform or Ansible.

The example runners are optional. [Bring your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

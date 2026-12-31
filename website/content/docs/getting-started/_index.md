---
title: Getting Started
no_list: true
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

[Controller 0.9 candidate · Request a composition or trace an output change]({{< relref "/docs/platform-090" >}})

[Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) and choose where to run the lab. In step 2, select Argo Workflows or Tekton Pipelines.

- **[Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}})** — deploy NGINX on Kind or an existing Kubernetes test cluster and correct drift.
- **[EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}})** — use EKS Pod Identity to create a private S3 bucket in a sandbox account. AWS charges apply.
- **[Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure the NGINX page and repair a manual edit.
- **[Kind · Backstage]({{< relref "/docs/getting-started/backstage-kind" >}})** — request NGINX or HTTP Echo through a Golden Path with Terraform or Ansible.

The example runners are optional. [Bring your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

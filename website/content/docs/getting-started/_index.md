---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

[Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) and choose where to run the lab. In step 2, select Argo Workflows or Tekton Pipelines.

- **[Kind or an existing Kubernetes test cluster]({{< relref "/docs/getting-started/quickstart" >}})** — deploy NGINX with Terraform using Argo or Tekton and correct drift.
- **[EKS]({{< relref "/docs/eks-labs/s3" >}})** — create a private S3 bucket with Terraform in a sandbox account with Pod Identity and S3. AWS charges apply.
- **[Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure the NGINX page and repair a manual edit.

The example runners are optional. [Bring your own image and plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

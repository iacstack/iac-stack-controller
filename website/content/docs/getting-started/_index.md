---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

[Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) and choose where to run the lab. In step 2, select Argo Workflows or Tekton Pipelines.

- **[Kind]({{< relref "/docs/getting-started/quickstart" >}})** — create a local Docker cluster and a ServiceAccount with OpenTofu.
- **[Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — use an existing test cluster with dynamic volumes.
- **[EKS]({{< relref "/docs/eks-labs/s3" >}})** — create a security group with Terraform in a sandbox account with Pod Identity and S3. AWS charges apply.

To see an application in the browser, [deploy an NGINX page with Terraform on Kind]({{< relref "/docs/getting-started/quickstart-nginx" >}}).

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

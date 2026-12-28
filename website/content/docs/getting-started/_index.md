---
title: Getting Started
linkTitle: Getting Started
description: Install on Kubernetes or choose a hands-on example.
weight: 5
---

**[Deploy an NGINX page with Terraform on Kind]({{< relref "/docs/getting-started/quickstart-nginx" >}}).** Review the plan, approve it with the CLI and open the page in your browser. Then scale from two replicas to five and approve the drift correction through Argo Workflows. For `hello-stack` tutorials, use the [OpenTofu lab]({{< relref "/docs/getting-started/quickstart" >}}#opentofu).

## Choose one v0.8.5 quickstart

**Required:** [Install kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) and check the version.

- [Kind · PVC]({{< relref "/docs/getting-started/quickstart" >}}) · Docker. The guide creates the cluster.
- [Kubernetes · PVC]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · Isolated cluster with dynamic storage
- [EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) · AWS sandbox, Pod Identity and S3. Charges apply.

Choose Argo or Tekton once inside your guide.

## After your first lab

- [Generate and validate your own workflow]({{< relref "/docs/getting-started/generate" >}}) (no cluster required).
- [Direct apply, OPA and drift]({{< relref "/docs/labs" >}}).
- [Cron and remediation windows]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) and [on-demand execution]({{< relref "/docs/reference/run-requests" >}}).
- [Install with Helm]({{< relref "/docs/getting-started/helm" >}}), [approval and permissions]({{< relref "/docs/operations/approval" >}}) and [architecture]({{< relref "/docs/architecture" >}}).

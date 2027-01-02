---
title: Hands-on Labs
description: Choose a local lab without a cloud account or run Terraform against AWS in EKS.
weight: 10
no_list: true
aliases: ["/labs/"]
---

[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Web server lab]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})

Start with [the Quickstarts]({{< relref "/docs/getting-started" >}}). The Terraform labs let you choose Argo Workflows or Tekton Pipelines. The Composition lab uses Argo Workflows.

## Local labs with Kind

**Prerequisites** — Docker, Kind, kubectl, Helm 3+, Bash, unzip and sha256sum on Linux/amd64. The legacy ConfigMap exercises also use Git, curl and jq.

| I want to… | Recipe |
| --- | --- |
| Run the first stack | [Review the Terraform plan for NGINX]({{< relref "/docs/getting-started/quickstart" >}}). |
| Request infrastructure in the portal | [Lab · Backstage]({{< relref "/docs/labs/backstage" >}}) · Golden Paths |
| Request two services and fix drift on one | [Composition on Kind]({{< relref "/docs/getting-started/composition-kind" >}}) |
| Compare historical PVC workflows · v0.8.5 | [Direct]({{< relref "/docs/kind-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}). |
| Skip manual review in the lab | [Direct apply with Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Review a plan in Argo | [Pause and approve or reject]({{< relref "/docs/kind-labs" >}}#1-manual-approval). This is native Argo approval. |
| Enforce a policy | [Compare OPA Allow and Deny outcomes]({{< relref "/docs/kind-labs" >}}#2-opa-governance). |
| Observe drift and reconciliation | [Edit a ConfigMap outside the workflow]({{< relref "/docs/kind-labs" >}}#3-change-a-configmap-outside-the-workflow) and see it restored. |
| Trigger another run | [Reconcile a ConfigMap on a schedule or through the Kubernetes API]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). A request does not bypass approval; this is not a native external event listener. |

For NGINX, continue with [Kind drift]({{< relref "/docs/getting-started/quickstart" >}}#verified). The [OpenTofu drift]({{< relref "/docs/tutorials/manual-drift" >}}) and [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}) tutorials use a separate environment.

The Kind quickstart records decisions as `IaCStackApproval`. Only the separate native approval exercise uses the Argo form. [Managed approval contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md)

**[Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** configures the page on the NGINX volume with manual approval and verification.

## AWS labs on EKS

To create a private S3 bucket with manual approval, follow the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}) through cleanup. Choose Argo or Tekton in step 2. Use a disposable account. AWS charges apply.

### Legacy exercises (not Quickstarts)

For the **v0.8.5 labs**, use the PVC setup in a fresh sandbox for [direct apply without human review]({{< relref "/docs/eks-labs/direct-apply" >}}) or [OPA decisions with managed review and denial]({{< relref "/docs/eks-labs/opa-governance" >}}). Follow the cleanup instructions for your chosen scenario.

Use the [earlier lab setup]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#how-to-read-the-lab-files) in a separate cluster. The exercises below use a different configuration.

- [HTML report and native Argo approval]({{< relref "/docs/eks-labs/manual-approval" >}}).
- [Clean up the sandbox lab]({{< relref "/docs/eks-labs/cleanup" >}}) after the run.

The EC2 reconciliation video illustrates drift. To practice locally, [try the NGINX exercise]({{< relref "/docs/getting-started/quickstart#verified" >}}).

{{< alpha-guide "labs/composable" >}}

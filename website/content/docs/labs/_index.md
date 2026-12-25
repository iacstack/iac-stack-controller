---
title: Hands-on Labs
description: Choose a local lab without a cloud account or run Terraform against AWS in an existing EKS sandbox.
weight: 10
aliases: ["/labs/"]
---

Run a recipe to see what happens in a real workflow. Choose **Kind** for a disposable local cluster or **AWS** when you already have a sandbox EKS cluster. These are separate tracks.

**Start here** — [Review a local plan and decide whether to create the ConfigMap]({{< relref "/docs/getting-started/quickstart" >}}). This managed Kind example is a preview.

## Local labs with Kind

**Prerequisites** — Docker, Kind, kubectl, Helm 3+, Bash, jq and sha256sum on Linux/amd64. The separate direct and OPA exercises also use Git and curl.

| I want to… | Recipe |
| --- | --- |
| Run the first stack | [Approve or reject the OpenTofu plan]({{< relref "/docs/getting-started/quickstart" >}}). |
| Skip manual review in the lab | [Direct apply with Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Review a plan in Argo | [Pause and approve or reject]({{< relref "/docs/kind-labs" >}}#1-manual-approval). This is native Argo approval. |
| Enforce a policy | [Compare OPA Allow and Deny outcomes]({{< relref "/docs/kind-labs" >}}#2-opa-governance). |
| Observe drift and reconciliation | [Edit a ConfigMap outside the workflow]({{< relref "/docs/kind-labs" >}}#3-change-a-configmap-outside-the-workflow) and see it restored. |
| Trigger another run | [Reconcile a ConfigMap on a schedule or through the Kubernetes API]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). A request does not bypass approval; this is not a native external event listener. |

**Managed approval is a different mode.** [Review and approve from the terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it) with an explicitly configured workflow, a private Argo artifact repository, and approval permissions. This is not the default Argo pause in the local lab.

**Nginx and Ansible (separate preview):** the [independent Kind lab](https://github.com/iacstack/iac-stack-controller/blob/main/labs/ansible-kind/README.md) configures Nginx with a ConfigMap. It uses the earlier v0.3 baseline and is not v0.4-qualified. The ConfigMap drift recipe above uses Terraform or OpenTofu, not Ansible.

## AWS labs on EKS

**Prerequisites:** an existing sandbox EKS cluster with Linux/amd64 nodes, EKS Pod Identity, a private S3 bucket, and the tools and permissions in the [EKS setup guide]({{< relref "/docs/eks-labs" >}}). These recipes use Terraform, create real AWS resources, and can incur costs. They were not requalified on EKS for this release.

- [Manual approval]({{< relref "/docs/eks-labs/manual-approval" >}}): review the HTML plan before allowing the workflow to apply.
- [Direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}): create a security group with no inbound rules and verify it with the AWS CLI.
- [OPA governance and drift]({{< relref "/docs/eks-labs/opa-governance" >}}): compare auto-apply, denial, and manual review.
- [Clean up the sandbox lab]({{< relref "/docs/eks-labs/cleanup" >}}) after the run.

**Not published as runnable recipes:** the EC2 reconciliation video is a demonstration, not the security-group recipe; EC2 configuration over SSM and AWS CLI/Bash Day-2 automation are planned.

{{< alpha-guide "labs/composable" >}}

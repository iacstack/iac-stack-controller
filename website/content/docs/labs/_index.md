---
title: Hands-on Labs
description: Choose a local lab without a cloud account or run Terraform against AWS in an existing EKS sandbox.
weight: 10
aliases: ["/labs/"]
---

Choose one v0.7.0 preview. Wait for qualification and package publication. All three guides use manual approval and a plain-text plan.

1. [Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) — create a ServiceAccount in a test cluster.
2. [Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}}) — create a disposable local cluster without AWS.
3. [EKS sandbox]({{< relref "/docs/eks-labs" >}}) — provision a real security group with Terraform.

## Local labs with Kind

**Prerequisites** — Docker, Kind, kubectl, Helm 3+, Bash, unzip and sha256sum on Linux/amd64. The legacy ConfigMap exercises also use Git, curl and jq.

| I want to… | Recipe |
| --- | --- |
| Run the first stack | [Approve or reject the OpenTofu plan]({{< relref "/docs/getting-started/quickstart" >}}). |
| Compare PVC workflows in a fresh cluster | [Direct]({{< relref "/docs/kind-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/kind-labs/opa-governance" >}}). |
| Skip manual review in the lab | [Direct apply with Kind]({{< relref "/docs/getting-started/quickstart-direct" >}}). |
| Review a plan in Argo | [Pause and approve or reject]({{< relref "/docs/kind-labs" >}}#1-manual-approval). This is native Argo approval. |
| Enforce a policy | [Compare OPA Allow and Deny outcomes]({{< relref "/docs/kind-labs" >}}#2-opa-governance). |
| Observe drift and reconciliation | [Edit a ConfigMap outside the workflow]({{< relref "/docs/kind-labs" >}}#3-change-a-configmap-outside-the-workflow) and see it restored. |
| Trigger another run | [Reconcile a ConfigMap on a schedule or through the Kubernetes API]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}). A request does not bypass approval; this is not a native external event listener. |

After verifying the ServiceAccount on Kind, try [drift]({{< relref "/docs/tutorials/manual-drift" >}}) or [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}) before cleanup. The ConfigMap exercises use the separate Direct setup.

The Kind quickstart records decisions as `IaCStackApproval`. Only the separate native approval exercise uses the Argo form. [Managed approval contract](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md)

**Nginx and Ansible (separate preview):** the [independent Kind lab](https://github.com/iacstack/iac-stack-controller/blob/main/labs/ansible-kind/README.md) configures Nginx with a ConfigMap. It uses the earlier v0.3 baseline and is not v0.4-qualified. The ConfigMap drift recipe above uses Terraform or OpenTofu, not Ansible.

## AWS labs on EKS

To create a security group with manual approval, follow the [EKS quickstart · AWS]({{< relref "/docs/eks-labs" >}}) through cleanup. This preview uses EBS for state and the Kubernetes API for review. Use a disposable account. AWS charges apply.

### Advanced exercises in a separate environment

[Use a private S3 backend and review artifacts]({{< relref "/docs/eks-labs/s3" >}}) in a fresh sandbox.

In a fresh sandbox, reuse the PVC setup for [direct apply without human review]({{< relref "/docs/eks-labs/direct-apply" >}}) or [OPA decisions with managed review and denial]({{< relref "/docs/eks-labs/opa-governance" >}}). Follow the cleanup instructions for your chosen scenario.

Use the [earlier lab setup]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#how-to-read-the-lab-files) in a separate cluster. The exercises below use a different configuration.

- [HTML report and native Argo approval]({{< relref "/docs/eks-labs/manual-approval" >}}).
- [Clean up the sandbox lab]({{< relref "/docs/eks-labs/cleanup" >}}) after the run.

**Not published as runnable recipes:** the EC2 reconciliation video is a demonstration, not the security-group recipe; EC2 configuration over SSM and AWS CLI/Bash Day-2 automation are planned.

{{< alpha-guide "labs/composable" >}}

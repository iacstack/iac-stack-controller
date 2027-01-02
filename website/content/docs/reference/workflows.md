---
title: "Reference workflows"
description: "Argo · Tekton · Terraform · Ansible · OpenTofu"
weight: 26
---

Choose a scenario and use files from the same profile. Runners are examples. Bring your own images, plugins, collections and providers. The engine orchestrates steps. The workflow implements the registered contract.

| Scenario | Engine | Profile | Use |
| --- | --- | --- | --- |
| [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}?engine=argo) | Argo | `terraform-manual` | NGINX · PVC |
| [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}?engine=tekton) | Tekton | `terraform-manual` | NGINX · PVC |
| [Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}}?engine=argo) | Argo | `terraform-manual` | S3 · SQS |
| [Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}}?engine=tekton) | Tekton | `terraform-manual` | S3 · SQS |
| [Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}?engine=argo) | Argo | `ansible-manual` | NGINX page |
| [Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}?engine=tekton) | Tekton | `ansible-manual` | NGINX page |

## Files by environment

For each group, `values.yaml` registers the alias and contract, `resources.yaml` prepares identities, permissions and volumes, and `workflow.yaml` orchestrates execution. Choose one combination per test installation. To combine profiles, keep existing aliases, choose distinct names for aliases on different engines and check ownership of shared resources.

### Kind · Terraform

- **Argo** · [values.yaml]({{< site-asset "examples/terraform-nginx/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-nginx/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-nginx/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/terraform-nginx/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-nginx/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-nginx/tekton/workflow.yaml" >}})

### EKS · Terraform

- **Argo** · [values.yaml]({{< site-asset "examples/terraform-eks/argo/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-eks/argo/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-eks/argo/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/terraform-eks/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-eks/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-eks/tekton/workflow.yaml" >}})

### Kind · Ansible

- **Argo** · [values.yaml]({{< site-asset "examples/ansible-kind/argo/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/ansible-kind/argo/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/ansible-kind/argo/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/ansible-kind/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/ansible-kind/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/ansible-kind/tekton/workflow.yaml" >}})

## OpenTofu and other profiles

- [OpenTofu on Argo]({{< relref "/docs/getting-started/helm" >}}#hello-stack) demonstrates native template selection with `hello-stack` on a separate cluster.
- [OPA]({{< relref "/docs/tutorials/build-pipeline" >}}) and [on-demand operations]({{< relref "/docs/tutorials/ondemand-day2" >}}) use specific targets. Preserve target checks when adapting the examples.
- [Build your own runner]({{< relref "/docs/tutorials/custom-runner" >}}) and [validate the definition]({{< relref "/docs/getting-started/generate" >}}) before publishing a profile.

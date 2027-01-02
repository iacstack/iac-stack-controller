---
title: "Workflows de referência"
description: "Argo · Tekton · Terraform · Ansible · OpenTofu"
weight: 26
---

Escolha o cenário e consulte os arquivos do mesmo perfil. Os runners são referências. Pode usar imagens próprias com os plugins, coleções e provedores da sua equipe. O motor orquestra as etapas. O workflow implementa o contrato do perfil publicado.

| Cenário | Motor | Perfil | Uso |
| --- | --- | --- | --- |
| [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}?engine=argo) | Argo | `terraform-manual` | NGINX · PVC |
| [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}?engine=tekton) | Tekton | `terraform-manual` | NGINX · PVC |
| [Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}}?engine=argo) | Argo | `terraform-manual` | S3 · SQS |
| [Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}}?engine=tekton) | Tekton | `terraform-manual` | S3 · SQS |
| [Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}?engine=argo) | Argo | `ansible-manual` | Página do NGINX |
| [Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}?engine=tekton) | Tekton | `ansible-manual` | Página do NGINX |

## Arquivos por ambiente

Em cada grupo, `values.yaml` registra o alias e o contrato, `resources.yaml` prepara as identidades, permissões e volumes, e `workflow.yaml` descreve a execução. Escolha uma combinação por instalação de teste. Para combinar perfis, preserve os aliases existentes, dê nomes distintos a aliases de motores diferentes e confira a posse dos recursos compartilhados.

### Kind · Terraform

- **Argo** · [values.yaml]({{< site-asset "examples/terraform-nginx/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-nginx/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-nginx/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/terraform-nginx/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-nginx/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-nginx/tekton/workflow.yaml" >}})

### EKS · Terraform

- **Argo** · [values.yaml]({{< site-asset "examples/terraform-eks/argo/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-eks/argo/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-eks/argo/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/terraform-eks/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/terraform-eks/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/terraform-eks/tekton/workflow.yaml" >}})

### Kind · Ansible

- **Argo** · [values.yaml]({{< site-asset "examples/ansible-kind/argo/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/ansible-kind/argo/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/ansible-kind/argo/workflow.yaml" >}})
- **Tekton** · [values.yaml]({{< site-asset "examples/ansible-kind/tekton/values.yaml" >}}) · [resources.yaml]({{< site-asset "examples/ansible-kind/tekton/resources.yaml" >}}) · [workflow.yaml]({{< site-asset "examples/ansible-kind/tekton/workflow.yaml" >}})

## OpenTofu e outros perfis

- [OpenTofu com Argo]({{< relref "/docs/getting-started/helm" >}}#hello-stack) demonstra a seleção nativa de template com `hello-stack` em um cluster separado.
- [OPA]({{< relref "/docs/tutorials/build-pipeline" >}}) e [operações sob demanda]({{< relref "/docs/tutorials/ondemand-day2" >}}) usam alvos específicos. Preserve as verificações do exemplo ao adaptá-lo.
- [Crie seu runner]({{< relref "/docs/tutorials/custom-runner" >}}) e [valide a definição]({{< relref "/docs/getting-started/generate" >}}) antes de publicar o perfil.

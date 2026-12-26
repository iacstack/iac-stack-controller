---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**Candidata v0.8.0.** Aguarde a homologação e os arquivos da release.

Escolha um guia e siga até a limpeza. Use [o plugin]({{< relref "/docs/getting-started/install-cli" >}}) para revisar o plano e aprovar ou rejeitar a mudança. Use o plugin, o chart e o runner da v0.8.0 juntos.

1. **[Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — Crie uma ServiceAccount com OpenTofu em um cluster de testes que você já tem.
2. **[Kind do zero]({{< relref "/docs/getting-started/quickstart" >}})** — Crie um cluster local descartável e a mesma ServiceAccount, sem conta AWS.
3. **[EKS em sandbox]({{< relref "/docs/eks-labs" >}})** — Crie um Security Group com Terraform e Pod Identity. Use uma conta AWS descartável. A política EC2 restrita aguarda validação no EKS. Há custos.

A aprovação vale para o plano revisado. Antes de alterar o recurso, o runner ainda precisa obter a autorização técnica do controller e confirmar o claim.

**Quickstarts com Tekton experimental** · [Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Configuração e próximos passos

[Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) · [Aprovação e permissões]({{< relref "/docs/operations/approval" >}})

Depois de entender a aprovação, compare [Direct, OPA e drift]({{< relref "/docs/labs" >}}), [reconciliação periódica]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).

Para administrar a plataforma, consulte [identidade e RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [arquitetura]({{< relref "/docs/architecture" >}}) e [registro de workflows]({{< relref "/docs/tutorials/create-workflow" >}}).

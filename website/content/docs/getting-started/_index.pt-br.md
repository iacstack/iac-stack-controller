---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

Escolha um ambiente e siga o mesmo guia até a limpeza. As duas prévias usam aprovação manual gerenciada e aguardam homologação em ambiente limpo. Revise o plano em texto no terminal e decida se o workflow pode prosseguir.

- **[Quickstart Kind · sem AWS]({{< relref "/docs/getting-started/quickstart" >}})** — crie um ConfigMap com OpenTofu em um cluster local descartável. Basta o kubectl para revisar e decidir.
- **[Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}})** — crie um Security Group com Terraform em um EKS existente. Use uma conta AWS descartável, com permissões amplas para o runner, o plugin e acesso HTTPS ao Argo Server. Há custos de AWS.

A aprovação vale para o plano revisado. Antes de alterar o recurso, o runner ainda precisa obter a autorização técnica do controller e confirmar o claim.

## Configuração e próximos passos

[Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) · [Aprovação e permissões]({{< relref "/docs/operations/approval" >}})

Depois de entender a aprovação, compare [Direct, OPA e drift]({{< relref "/docs/labs" >}}), [reconciliação periódica]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).

Para administrar a plataforma, consulte [identidade e RBAC]({{< relref "/docs/operations/rbac-identity" >}}), [arquitetura]({{< relref "/docs/architecture" >}}) e [registro de workflows]({{< relref "/docs/tutorials/create-workflow" >}}).

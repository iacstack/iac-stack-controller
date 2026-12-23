---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

## Escolha por onde começar

| Trilha | Você precisa de | Primeiro resultado |
| --- | --- | --- |
| [Kubernetes: instale no seu cluster]({{< relref "/docs/getting-started/helm" >}}) | Contexto Kubernetes autorizado, Helm, acesso aos registries necessários e Argo Workflows (instalado ou instalável). | Execute o workflow direto e crie um ConfigMap. |
| [Kind: experimente sem AWS]({{< relref "/docs/getting-started/quickstart" >}}) | Docker ou outro runtime compatível com Kind, além de Kind, kubectl e Helm. | O controller executa um workflow e cria um ConfigMap. Depois você pode testar aprovação, OPA e drift no mesmo cluster. |
| [EKS: execute Terraform na AWS]({{< relref "/docs/eks-labs" >}}) | Um EKS de sandbox já criado, acesso ao cluster, Pod Identity e armazenamento S3. O guia explica o que preparar. | Um Security Group criado pelo Terraform. Em seguida, há exercícios de aprovação manual e governança com OPA. |

Já tem um cluster Kubernetes? Comece pela [instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Se ainda não tem um cluster, o quickstart local oferece um ambiente descartável. Os laboratórios são trilhas de aprendizado opcionais e independentes.

[Compare todos os laboratórios por cenário]({{< relref "/docs/labs" >}}) ou [entenda o papel do controller]({{< relref "/docs/concepts" >}}) antes de instalar.

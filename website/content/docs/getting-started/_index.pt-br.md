---
title: Primeiros passos
linkTitle: Comece aqui
description: Escolha o laboratório local no Kind ou a trilha de Terraform no EKS.
weight: 5
---

## Escolha por onde começar

| Trilha | Você precisa de | Primeiro resultado |
| --- | --- | --- |
| [Kind: experimente sem AWS]({{< relref "/docs/getting-started/quickstart" >}}) | Docker ou outro runtime compatível com Kind, além de Kind, kubectl e Helm. | O controller executa um workflow e cria um ConfigMap. Depois você pode testar aprovação, OPA e drift no mesmo cluster. |
| [EKS: execute Terraform na AWS]({{< relref "/docs/eks-labs" >}}) | Um EKS de sandbox já criado, acesso ao cluster, Pod Identity e armazenamento S3. O guia explica o que preparar. | Um Security Group criado pelo Terraform. Em seguida, há exercícios de aprovação manual e governança com OPA. |

Se é a primeira vez que você usa o controller, comece com **Kind**. As trilhas são independentes: você não precisa concluir Kind para seguir no EKS.

Já tem um Kubernetes e só quer instalar o controller? Use a [instalação com Helm]({{< relref "/docs/getting-started/helm" >}}). Kind e AWS são ambientes de exemplo, não dependências do produto.

[Compare todos os laboratórios por cenário]({{< relref "/docs/labs" >}}) ou [entenda o papel do controller]({{< relref "/docs/concepts" >}}) antes de instalar.

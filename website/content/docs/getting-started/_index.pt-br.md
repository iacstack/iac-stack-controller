---
title: Primeiros passos
description: Escolha um quickstart local, cluster Kubernetes existente ou integração AWS.
weight: 10
---

O IaC Stack Controller roda no Kubernetes. Helm é o método de instalação do controller, seja em Kind, cluster gerenciado ou autogerenciado. Kind e AWS não são dependências do produto.

## Escolha seu ambiente

| Caminho | Quando usar |
| --- | --- |
| [Quickstart com Kind]({{< relref "/docs/getting-started/quickstart" >}}) | Primeiro contato: crie um cluster Kubernetes local descartável, instale a release e execute um exemplo de ConfigMap sem credenciais cloud. |
| [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) | Você já tem um cluster Kubernetes. Siga a instalação Helm comum e execute a primeira stack. |
| [Integração Amazon EKS]({{< relref "/docs/getting-started/eks" >}}) | Use a instalação comum no EKS e configure identidade AWS do workflow, state S3 e artifacts S3. |

Os três caminhos usam o mesmo chart, API IaCStack, controller, imagens de runner e contrato de execução. A release inicial destina-se a Linux/amd64. Confira os requisitos Kubernetes e Argo no guia de instalação; a compatibilidade entre distribuições ainda não está certificada.

## Sequência comum de instalação

1. Selecione um ambiente Kubernetes isolado.
2. Instale ou confira o Argo Workflows.
3. Instale IaC Stack Controller via Helm com alias de workflow cadastrado.
4. Aplique o WorkflowTemplate e a primeira IaCStack.
5. Confira status da IaCStack, workflow Argo e recurso gerenciado.

O quickstart Kind aponta para a instalação comum; o guia EKS adiciona apenas integrações AWS. Após a primeira stack, explore os [tutoriais de workflows]({{< relref "/docs/tutorials" >}}).

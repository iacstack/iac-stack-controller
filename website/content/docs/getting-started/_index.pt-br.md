---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

O IaC Stack coordena provisionamento e operações de infraestrutura pelo Kubernetes, sem substituir seu Terraform, OpenTofu ou motor de workflow.

Nestes seis guias você vai registrar uma automação, declarar uma stack, revisar o plano, aprovar a mudança e conferir o recurso criado. Você também vai aprender a remover os recursos do laboratório.

**IaC Stack v0.8.0 · Aprovação manual · Argo Workflows ou Tekton Pipelines**

Comece por **Kind** se você não tem um cluster. Use Kubernetes existente se sua plataforma já oferece uma StorageClass. Escolha EKS se quiser testar Terraform com AWS e state no S3. Todos os guias usam a [CLI da v0.8.0]({{< relref "/docs/getting-started/install-cli" >}}).

## Quickstarts com Argo Workflows

O Argo é o motor padrão. Os guias usam um WorkflowTemplate da release, que você inspeciona e registra antes de declarar a stack.

| Quickstart | O que você vai criar | Backend de state |
| --- | --- | --- |
| [1. Kind · PVC]({{< relref "/docs/getting-started/quickstart" >}}) | ServiceAccount com OpenTofu, sem AWS | PVC local |
| [2. Kubernetes · PVC]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | ServiceAccount com OpenTofu | PVC via StorageClass |
| [3. EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) | Security Group sem regras com Terraform | S3 |

## Quickstarts com Tekton Pipelines

O Tekton é um motor suportado, configurado explicitamente. Não precisa do Argo numa instalação exclusiva de Tekton. Na primeira instalação, siga o [preparo da plataforma]({{< relref "/docs/getting-started/tekton-setup" >}}); depois você gera a Pipeline pela CLI, valida o contrato, versiona e registra a definição.

| Quickstart | O que você vai criar | Backend de state |
| --- | --- | --- |
| [1. Kind · PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) | ServiceAccount com OpenTofu, sem AWS | PVC local |
| [2. Kubernetes · PVC]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) | ServiceAccount com OpenTofu | PVC via StorageClass |
| [3. EKS · S3]({{< relref "/docs/getting-started/tekton-eks" >}}) | Security Group sem regras com Terraform | S3 |

> Os roteiros EKS usam AWS real e podem gerar custos. Use uma conta de laboratório. No Argo com S3, o plano também usa artefatos privados.

## O que acontece em cada Quickstart

1. Confira o ambiente e instale a CLI.
2. Prepare o motor, controller, identidade de execução e backend de state.
3. Inspecione e registre o workflow.
4. Declare a intenção da stack.
5. Revise e aprove o plano atual.
6. Confira a execução e o recurso real.
7. Observe o drift quando o guia indicar e limpe o laboratório conforme o roteiro.

A aprovação humana vale para o plano revisado; a execução ainda precisa da autorização técnica do controller. Use juntos o plugin, chart e runner da mesma versão.

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Reconciliação periódica]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

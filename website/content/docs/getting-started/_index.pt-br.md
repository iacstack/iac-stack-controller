---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**Primeira stack? [Comece com Kind e Argo Workflows]({{< relref "/docs/getting-started/quickstart" >}}).** Você vai revisar um plano com uma única inclusão. Após a aprovação, o OpenTofu cria a ServiceAccount `hello-stack`. Leia a anotação para confirmar o resultado. Esse teste dispensa conta AWS.

## Escolha um quickstart da v0.8.0

| Ambiente | Argo Workflows | Tekton Pipelines | O que você precisa |
| --- | --- | --- | --- |
| Kind · PVC | [Argo · Kind]({{< relref "/docs/getting-started/quickstart" >}}) | [Tekton · Kind]({{< relref "/docs/getting-started/tekton-kind" >}}) | Docker. O guia cria o cluster. |
| Kubernetes · PVC | [Argo · Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Tekton · Kubernetes]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) | Cluster isolado com provisionamento dinâmico de volumes |
| EKS · S3 | [Argo · EKS]({{< relref "/docs/eks-labs/s3" >}}) | [Tekton · EKS]({{< relref "/docs/getting-started/tekton-eks" >}}) | Conta AWS de teste, Pod Identity e S3. Há custos. |

**Argo Workflows** usa um template da release. **Tekton Pipelines** funciona sem Argo e precisa de [kit e runner estendido]({{< relref "/docs/getting-started/tekton-setup" >}}). O Argo CD é opcional para [entrega via GitOps]({{< relref "/docs/tutorials/sync-from-git" >}}).

Cada guia inclui acesso ao cluster, instalação da CLI e limpeza. Registre o workflow antes de criar a `IaCStack`. Acompanhe a execução com `status` e `steps`, leia o plano com `plan` e aprove só a mudança revisada. Ao ver `Verified`, confira a ServiceAccount ou o grupo de segurança na AWS.

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

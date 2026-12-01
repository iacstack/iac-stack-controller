---
title: Quickstart com Kind
description: Experimente a release publicada em um cluster Kubernetes local descartável.
weight: 10
---

Use Kind para um primeiro contato reproduzível, sem credenciais AWS nem builds locais. Kind executa nodes Kubernetes em containers. Você vai criar um cluster, seguir o guia Helm compartilhado, reconciliar um ConfigMap e remover o lab ao terminar.

## 1. Prepare o cluster local

Pré-requisitos: Docker em execução ou provedor compatível com Kind, Kind, kubectl, Helm 3 ou superior, curl e shell compatível com Bash. Use nodes Linux/amd64 para a release inicial.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Instale e execute a primeira stack

Siga [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) no cluster que acabou de criar, a partir da etapa 1. As instruções instalam Argo Workflows se necessário, baixam chart e imagem da release publicada e criam um ConfigMap. Mantenha o shell e arquivos baixados para os próximos tutoriais.

Resultado esperado: a IaCStack termina com sucesso, o Argo conclui o workflow e o ConfigMap contém `Hello from IaCStack`.

## 3. Continue aprendendo

Mantenha o cluster para executar [Apply direto]({{< relref "/docs/tutorials/direct-apply" >}}), [Exemplos para consumidores]({{< relref "/docs/tutorials/consumer-examples" >}}) ou [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}). O exemplo com PVC requer StorageClass dinâmica padrão.

## 4. Limpe o laboratório

Exclua somente o cluster Kind descartável criado para este quickstart. Isso remove os recursos do lab e o state do backend Kubernetes.

```bash
kind delete cluster --name iacstack-quickstart
```

Para um cluster existente, siga o guia de instalação comum e suas instruções de limpeza restrita.

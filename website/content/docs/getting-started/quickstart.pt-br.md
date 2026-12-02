---
title: Quickstart com Kind
description: Experimente a release publicada em um cluster Kubernetes local descartável.
weight: 10
---

Use Kind para um primeiro contato reproduzível, sem credenciais AWS nem builds locais. Kind executa nodes Kubernetes em containers. Você vai criar um cluster e reconciliar um ConfigMap com aplicação direta. No mesmo cluster, teste aprovação manual, OPA e drift. Nenhuma etapa precisa de EKS ou de credenciais AWS.

## 1. Prepare o cluster local

Pré-requisitos: Docker em execução ou provedor compatível com Kind, Kind, kubectl, Helm 3 ou superior, curl e shell compatível com Bash. Use nodes Linux/amd64 para a release inicial.

```bash
kind create cluster --name iacstack-quickstart
kubectl config use-context kind-iacstack-quickstart
kubectl get nodes
```

## 2. Instale o controller e teste o apply direto

Siga [Instalação no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) no cluster que acabou de criar, a partir da etapa 1. As instruções instalam Argo Workflows se necessário, baixam chart e imagem da release publicada e criam um ConfigMap. Mantenha o shell e arquivos baixados para os próximos tutoriais.

Resultado esperado: a IaCStack termina com sucesso, o Argo conclui o workflow e o ConfigMap contém `Hello from IaCStack`.

O arquivo `stack.yaml` seleciona o alias `direct` em `controller-config.yaml`. Esse alias aponta para o WorkflowTemplate instalado a partir de `workflow-release.yaml`. O runner valida, planeja e aplica o ConfigMap no mesmo nó do Argo, sem etapa de aprovação nem OPA.

Abra [workflow.yaml]({{< site-asset "examples/quickstart/workflow.yaml" >}}) para ver como o Argo chama [validate-plan-apply.sh]({{< site-asset "examples/quickstart/scripts/validate-plan-apply.sh" >}}). O [kustomization.yaml]({{< site-asset "examples/quickstart/kustomization.yaml" >}}) embala o script em um ConfigMap que o pod monta somente para leitura. Aqui o log do nó basta: não há HTML personalizado nem OPA.

## 3. Teste aprovação, OPA e drift

Mantenha o cluster e o diretório `quickstart`. Siga os [Laboratórios no Kind]({{< relref "/docs/kind-labs" >}}) para testar a aprovação manual, decisões do OPA e a correção de uma alteração feita diretamente no ConfigMap.

## 4. Limpe o laboratório

Exclua somente o cluster Kind descartável criado para este quickstart. Isso remove os recursos do lab e o state do backend Kubernetes.

```bash
kind delete cluster --name iacstack-quickstart
```

Para um cluster existente, siga o guia de instalação comum e suas instruções de limpeza restrita.

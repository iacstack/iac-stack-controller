---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**[Publique uma página NGINX com Terraform no Kind]({{< relref "/docs/getting-started/quickstart-nginx" >}}).** Revise o plano no Argo Workflows, aprove pela CLI e abra a página no navegador. Depois, se quiser testar drift, altere de duas para cinco réplicas e aprove a correção. Para os tutoriais com `hello-stack`, use o [laboratório com OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}#opentofu).

## Escolha um quickstart da v0.8.5

| Ambiente | Argo Workflows | Tekton Pipelines | O que você precisa |
| --- | --- | --- | --- |
| Kind · PVC | [Argo · Kind]({{< relref "/docs/getting-started/quickstart" >}}) | [Tekton · Kind]({{< relref "/docs/getting-started/tekton-kind" >}}) | Docker. O guia cria o cluster. |
| Kubernetes · PVC | [Argo · Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Tekton · Kubernetes]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) | Cluster isolado com provisionamento dinâmico de volumes |
| EKS · S3 | [Argo · EKS]({{< relref "/docs/eks-labs/s3" >}}) | [Tekton · EKS]({{< relref "/docs/getting-started/tekton-eks" >}}) | Conta AWS de teste, Pod Identity e S3. Há custos. |

Para **Argo Workflows**, use o template do guia escolhido. **Tekton Pipelines** funciona sem Argo e precisa de [kit e runner estendido]({{< relref "/docs/getting-started/tekton-setup" >}}). O Argo CD é opcional para [entrega via GitOps]({{< relref "/docs/tutorials/sync-from-git" >}}).

No Kind, crie o cluster no próprio guia. Para Kubernetes e EKS, comece com kubectl conectado ao destino. Registre o workflow antes de criar a `IaCStack`. Acompanhe a execução com `status` e `steps`, leia o plano com `plan` e aprove só a mudança revisada. Ao ver `Verified`, confira a página do NGINX, a ServiceAccount ou o grupo de segurança na AWS, conforme o laboratório.

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

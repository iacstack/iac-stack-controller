---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

**[Publique uma página NGINX com Terraform no Kind]({{< relref "/docs/getting-started/quickstart-nginx" >}}).** Revise o plano no Argo Workflows, aprove pela CLI e abra a página no navegador. Depois, altere o número de réplicas de duas para cinco e aprove a correção do drift. Para os tutoriais com `hello-stack`, use o [laboratório com OpenTofu]({{< relref "/docs/getting-started/quickstart" >}}#opentofu).

## Escolha um quickstart da v0.8.5

**Obrigatório** · [Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e confira a versão.

- [Kind · PVC]({{< relref "/docs/getting-started/quickstart" >}}) · Docker. O guia cria o cluster.
- [Kubernetes · PVC]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · Cluster isolado com provisionamento dinâmico de volumes
- [EKS · S3]({{< relref "/docs/eks-labs/s3" >}}) · Conta AWS de teste, Pod Identity e S3. Há custos.

Escolha Argo ou Tekton uma vez dentro do guia.

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

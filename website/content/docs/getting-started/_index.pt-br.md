---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

[Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e escolha onde executar o laboratório. No passo 2, selecione Argo Workflows ou Tekton Pipelines.

- **[Kind]({{< relref "/docs/getting-started/quickstart" >}})** — crie um cluster local com Docker e uma ServiceAccount com OpenTofu.
- **[Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — use um cluster de teste existente com volumes dinâmicos.
- **[EKS]({{< relref "/docs/eks-labs/s3" >}})** — crie um Security Group com Terraform em uma conta de teste com Pod Identity e S3. Há custos na AWS.

Para ver uma aplicação no navegador, [publique uma página NGINX com Terraform no Kind]({{< relref "/docs/getting-started/quickstart-nginx" >}}).

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

---
title: Primeiros passos
linkTitle: Comece aqui
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

[Instale o kubectl iacstack v0.8.5]({{< relref "/docs/getting-started/install-cli" >}}) e escolha onde executar o laboratório. No passo 2, selecione Argo Workflows ou Tekton Pipelines.

- **[Kind ou cluster Kubernetes de teste]({{< relref "/docs/getting-started/quickstart" >}})** — publique o NGINX com Terraform usando Argo ou Tekton e corrija o drift.
- **[EKS]({{< relref "/docs/eks-labs/s3" >}})** — crie um bucket S3 privado com Terraform em uma conta de teste com Pod Identity e S3. Há custos na AWS.
- **[Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure a página do NGINX e corrija uma edição manual.

Os runners dos exemplos são opcionais. [Use sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

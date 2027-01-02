---
title: Primeiros passos
no_list: true
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

- **[Instalando a CLI]({{< relref "/docs/getting-started/install-cli" >}})** — use o plugin v0.9.2.
- **[Instalando o Controller]({{< relref "/docs/getting-started/helm" >}})** — instale no Kubernetes. Cada Quickstart já inclui sua própria instalação.
- **[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}})** — publique o NGINX no Kind ou em um cluster Kubernetes de teste e corrija o drift.
- **[Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind" >}})** · v0.9.2: faça um pedido, acompanhe duas Stacks e corrija o drift em uma delas.
- **[Quickstart EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}})** — use o EKS Pod Identity para criar um bucket S3 privado em uma conta de teste. Há custos na AWS.
- **[Quickstart Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure a página do NGINX e corrija uma edição manual.

Os runners dos exemplos são opcionais. [Use sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

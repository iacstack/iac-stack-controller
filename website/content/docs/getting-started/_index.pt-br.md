---
title: Primeiros passos
no_list: true
description: Instale no Kubernetes ou escolha um exemplo prático.
weight: 5
---

Escolha o laboratório antes de instalar a CLI. Para **Composition**, use a [CLI v0.9.1]({{< relref "/docs/getting-started/install-cli#cli-091" >}}). Para o **NGINX com uma Stack** e os outros roteiros abaixo, siga a [instalação da v0.8.5]({{< relref "/docs/getting-started/install-cli#plugin-download" >}}). Não misture as versões no mesmo terminal.

- **[Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}})** — publique o NGINX no Kind ou em um cluster Kubernetes de teste e corrija o drift.
- **[Kind · Composition]({{< relref "/docs/getting-started/composition-kind" >}})** · v0.9.1: faça um pedido, acompanhe duas Stacks e corrija o drift em uma delas.
- **[EKS · Terraform]({{< relref "/docs/eks-labs/s3" >}})** — use o EKS Pod Identity para criar um bucket S3 privado em uma conta de teste. Há custos na AWS.
- **[Kind · Ansible]({{< relref "/docs/getting-started/ansible-kind" >}})** — configure a página do NGINX e corrija uma edição manual.
- **[Kind · Backstage]({{< relref "/docs/getting-started/backstage-kind" >}})** — solicite NGINX ou HTTP Echo por um Golden Path com Terraform ou Ansible.

Os runners dos exemplos são opcionais. [Use sua própria imagem e plugins]({{< relref "/docs/tutorials/custom-runner" >}}).

## Depois do primeiro laboratório

- [Gerar e validar seu próprio workflow]({{< relref "/docs/getting-started/generate" >}}) (sem cluster).
- [Aplicação direta, OPA e drift]({{< relref "/docs/labs" >}}).
- [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) e [execução sob demanda]({{< relref "/docs/reference/run-requests" >}}).
- [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}), [aprovação e permissões]({{< relref "/docs/operations/approval" >}}) e [arquitetura]({{< relref "/docs/architecture" >}}).

---
title: IaC Stack Controller
description: Controller Kubernetes para orquestrar provisionamento e operações de Day 2 com Terraform, OpenTofu, Ansible e scripts.
---

**Orquestre mudanças de infraestrutura no Kubernetes**

Prévia em desenvolvimento · [Executar sob demanda]({{< relref "/docs/operations/orchestration#executar-sob-demanda" >}}) · [Monitorar e corrigir drift]({{< relref "/docs/operations/orchestration#monitorar-e-corrigir-drift" >}})

IaC Stack é um controller Kubernetes que orquestra provisionamento com Terraform e OpenTofu, configuração com Ansible e rotinas disparadas por agenda ou pela API.

A v0.8.0 permite usar templates nativos por nome e consultar execuções retidas com o plugin kubectl. Argo é o padrão. Tekton continua experimental e opcional.

> Os guias da v0.8.0 exigem os arquivos dessa versão nas [releases oficiais](https://github.com/iacstack/iac-stack-controller/releases). Se ainda não estiverem disponíveis, aguarde a publicação.

Reaproveite seus módulos e seu backend de state. Mantenha aprovação e diagnóstico no mesmo fluxo, respeitando o RBAC do cluster.

Escolha um guia e siga até a limpeza. Use [o plugin]({{< relref "/docs/getting-started/install-cli" >}}) para revisar o plano e aprovar ou rejeitar a mudança. Use o plugin, o chart e o runner da v0.8.0 juntos.

[Kubernetes existente]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) · [Kind do zero]({{< relref "/docs/getting-started/quickstart" >}}) · [EKS em sandbox]({{< relref "/docs/eks-labs" >}})

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

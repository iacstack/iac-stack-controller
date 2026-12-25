---
title: IaC Stack Controller
description: Controller Kubernetes para orquestrar provisionamento e operações de Day 2 com Terraform, OpenTofu, Ansible e scripts.
---

**Um jeito consistente de pedir, aprovar e acompanhar mudanças de infraestrutura.**

IaC Stack é um controller Kubernetes que orquestra provisionamento com Terraform e OpenTofu, configuração com Ansible e rotinas disparadas por agenda ou pela API.

A [v0.6.0](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.6.0) inclui janelas de remediação de drift periódico, retry e checagens de dependências. Argo permanece o padrão. Tekton é experimental e opcional.

Reaproveite seus módulos e seu backend de state. Mantenha aprovação e diagnóstico no mesmo fluxo, respeitando o RBAC do cluster.

[Comece com aprovação manual]({{< relref "/docs/getting-started/manual-quickstart" >}}) · [Documentação]({{< relref "/docs/getting-started" >}})

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

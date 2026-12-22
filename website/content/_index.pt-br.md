---
title: IaC Stack Controller
description: Controller Kubernetes para orquestrar provisionamento e operações de Day 2 com Terraform, OpenTofu, Ansible e scripts.
---

**Um jeito consistente de pedir, aprovar e acompanhar mudanças de infraestrutura.**

IaC Stack é um controller Kubernetes que orquestra provisionamento com Terraform e OpenTofu, configuração com Ansible e rotinas disparadas por agenda ou pela API.

Reaproveite seus módulos e seu backend de state. Mantenha aprovação e diagnóstico no mesmo fluxo, respeitando o RBAC do cluster.

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

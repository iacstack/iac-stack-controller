---
title: Tutoriais
description: Explore cinco pipelines, da aplicação direta à revisão de política, segurança e custo.
weight: 40
---

Os cinco workflows de exemplo usam o mesmo controller e a mesma API do Kubernetes. Selecione o alias configurado com `spec.workflowRef.name`.

- [Aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}})
- [Aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}})
- [Governança com OPA]({{< relref "/docs/tutorials/opa-governance" >}})
- [Revisão de segurança com Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}})
- [Revisão de custos com Infracost]({{< relref "/docs/tutorials/infracost-review" >}})

Para adaptar uma pipeline existente, veja [como trazer seu próprio workflow](https://github.com/iacstack/iac-stack-controller/blob/main/docs/workflow-examples.md#bring-your-own-workflow).

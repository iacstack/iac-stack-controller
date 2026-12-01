---
title: Tutoriais de workflows
description: Explore cinco pipelines, da aplicação direta à revisão de política, segurança e custo.
weight: 40
---

Os cinco workflows de exemplo usam o mesmo controller e a mesma API do Kubernetes. Selecione o alias configurado com `spec.workflowRef.name`.

- [Aplicação direta]({{< relref "/docs/tutorials/direct-apply" >}})
- [Aprovação manual]({{< relref "/docs/tutorials/manual-approval" >}})
- [Governança com OPA]({{< relref "/docs/tutorials/opa-governance" >}})
- [Revisão de segurança com Checkov]({{< relref "/docs/tutorials/checkov-security-review" >}})
- [Revisão de custos com Infracost]({{< relref "/docs/tutorials/infracost-review" >}})

Comece pelo tutorial de aplicação direta no Kind. Aprovação manual e OPA usam o ambiente da suíte de testes em Kind, com as políticas e os gates de laboratório. Checkov e Infracost têm exercícios de somente plan e templates de análise reutilizáveis para Argo.

[Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

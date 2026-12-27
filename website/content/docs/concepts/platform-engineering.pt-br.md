---
title: Integração com Platform Engineering
description: Componha o controller com IDPs, GitOps e interfaces de autosserviço.
weight: 20
---

O IaC Stack Controller pode compor o lifecycle de uma Internal Developer Platform. A arquitetura é conceitual: não inclui plugin nativo Backstage nem portal.

![Integração com Platform Engineering]({{< site-asset "diagrams/platform-engineering.pt-br.svg" >}})

| Camada | Responsabilidade |
| --- | --- |
| Experiência | Software Templates Backstage, IDP, CLI ou clientes API geram intenção |
| Entrega | PR Git e Argo CD/Flux ou serviço autorizado de API |
| Lifecycle | IaCStack e controller reconciliam e reportam status |
| Execução | Argo Workflows ou Tekton Pipelines, runner, política e aprovação |
| Infraestrutura | Providers Terraform/OpenTofu e backend existente |

## Um Golden Path

O time de plataforma oferece uma capability de compute. O desenvolvedor escolhe inputs aprovados num formulário. Um Software Template Backstage implementado pelo seu time renderiza o manifesto IaCStack em Git e abre PR. Argo CD ou Flux sincroniza após merge. O workflow governado registrado faz plan; o portal pode ler status por cliente Kubernetes com escopo restrito. Aceite no Git e aprovação do plano são distintos.

Exponha apenas aliases e inputs aprovados. Use RBAC e políticas de admissão para limitar namespaces, fontes, workflows e inputs. Use workload identity, isolamento entre tenants e acesso restrito a artifacts. Não permita que usuários do portal alterem WorkflowTemplates confiáveis ou escrevam status do controller. Propriedade do state e exclusão devem ser explícitas.

[Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) · [Traga seu próprio workflow]({{< relref "/docs/tutorials/bring-your-own" >}})

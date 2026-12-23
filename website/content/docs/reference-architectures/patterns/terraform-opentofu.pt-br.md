---
title: Terraform / OpenTofu
description: Governe o ciclo de infraestrutura do Git ao plan, aprovação, apply, verificação e drift.
weight: 10
---

Use este padrão quando sua infraestrutura já é gerenciada com Terraform ou OpenTofu, mas você quer um modelo comum de solicitação e reconciliação para diferentes squads e ambientes. Os módulos, providers e backends de state existentes continuam sendo utilizados.

[![Arquitetura de referência Terraform / OpenTofu: intenção no Git, IaC Stack Controller, execução governada, state e recursos.]({{< site-asset "media/reference-architectures/04-terraform-opentofu.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/04-terraform-opentofu.pt-br.svg" >}})

## Como a arquitetura funciona

1. Uma squad abre um pull request com uma `IaCStack`, selecionando uma revisão aprovada do módulo, inputs e alias de workflow. O Argo CD pode entregar o manifesto após o merge ao Kubernetes.
2. O IaC Stack Controller reconcilia a intenção e cria um Workflow Argo que referencia o template associado ao alias. O runner utiliza a identidade, o backend e o destino configurados para aquele ambiente.
3. Terraform ou OpenTofu gera o plano. O [IaC Policy Gate](https://policygate.iacstack.io/pt/), opcional, avalia o plano: Allow, RequireApproval ou Deny. Um workflow protegido verifica política e aprovação, obtém a autorização técnica e o claim vinculado à tentativa e só então aplica o plano salvo.
4. O workflow verifica o resultado e o publica pelo [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}). O IaC Stack registra o status e pode disparar verificações futuras de drift. Um resultado sem mudanças dispensa o apply.

O merge registra a revisão desejada. O sync do Argo CD entrega o manifesto ao Kubernetes. Para confirmar o provisionamento, consulte o status da stack e o resultado funcional daquela revisão.

## Exemplo de organização dos repositórios

| Repositório | Responsável e conteúdo |
| --- | --- |
| `iac-modules` | Plataforma ou equipe de módulos: módulos versionados Terraform/OpenTofu. |
| `platform-config` | Plataforma: aliases, identidades dos runners, templates e governança. |
| `infra-gitops` | Squad: declarações IaCStack em `uat/` e `prd/`, selecionando revisões aprovadas. |

Fixe revisões e promova mudanças entre ambientes por PRs revisados; não copie credenciais, plano ou state para o Git. O acesso ao backend e ao provider deve ter escopo independente, e cada destino de state deve ter um único escritor. [Identidade e permissões]({{< relref "/docs/operations/rbac-identity" >}}) explica a fronteira entre execução Argo e acesso à cloud.

## Trade-offs

- **Vantagem:** as equipes preservam seus módulos e backend, ganhando API Kubernetes, status de execução, evidências e fluxos de política comuns.
- **Custo:** a plataforma mantém imagens de runners, contrato do workflow, credenciais e isolamento de state. Aplicar as políticas depende do workflow configurado, não apenas de instalar o controller.
- **Quando adaptar:** use um workflow dedicado apenas a relatórios se o objetivo for visualizar planos de muitas stacks; não existe modo plan-only nativo no controller.

## Aprofunde-se

[Entrega por GitOps]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Use seu workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Integre o IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) · [Observabilidade]({{< relref "/docs/operations/observability" >}}) · [Documentação do Policy Gate](https://policygate.iacstack.io/pt/)

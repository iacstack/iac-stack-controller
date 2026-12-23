---
title: Autosserviço com Backstage
description: Ofereça capacidades de infraestrutura aprovadas pelo portal de desenvolvimento, GitOps e contrato IaC Stack.
weight: 40
---

Uma squad deveria conseguir solicitar uma capacidade, como um banco de dados ou ambiente de aplicação, sem conhecer todos os módulos Terraform, runners e identidades da cloud. Nesta arquitetura de referência, Backstage oferece a experiência, Git guarda a intenção durável e IaC Stack coordena a execução da infraestrutura.

[![Autosserviço com Backstage: a squad seleciona uma capacidade, abre uma solicitação no Git e acompanha a entrega governada da infraestrutura e da aplicação.]({{< site-asset "media/reference-architectures/07-self-service.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/07-self-service.pt-br.svg" >}})

## Como a arquitetura funciona

1. Um [Software Template do Backstage](https://backstage.io/docs/features/software-templates/) pergunta o ambiente, a capacidade e os inputs de negócio permitidos. Uma entidade de catálogo registra a responsabilidade e aponta para os repositórios relevantes.
2. A equipe configura uma ação do Scaffolder com permissão para abrir um PR no repositório de infraestrutura. O template gera as declarações IaCStack e usa essa ação para propor a mudança. A revisão verifica a capacidade solicitada, ambiente e inputs. Após o merge, Argo CD sincroniza as declarações com o cluster Kubernetes apropriado.
3. O IaC Stack coordena os workflows registrados. Terraform/OpenTofu provisiona a infraestrutura e, se configurado, o [IaC Policy Gate](https://policygate.iacstack.io/pt/) avalia o plano. Aprovação humana e autorização técnica permanecem distintas da aprovação no Git.
4. Um workflow confiável publica metadados de conexão aprovados e referências de segredos. A entrega da aplicação usa seu próprio build de CI, digest de imagem OCI e PR de promoção, implantando quando a infraestrutura necessária é verificada. Argo CD sincroniza os manifestos da aplicação; verificações de saúde confirmam sua disponibilidade.

Uma entrada de catálogo identifica o responsável; não constitui autorização para modificar infraestrutura. O portal não é o motor de execução.

## Exemplo de organização dos repositórios

| Repositório | Responsável e conteúdo |
| --- | --- |
| `service-catalog` | Plataforma: Software Templates, versões das capacidades e entidades de catálogo. |
| `platform-config` | Plataforma: aliases, identidades e mapeamentos de políticas. |
| `infra-gitops` | Squad: declarações IaCStack revisadas por ambiente e suas dependências. |
| `payments-api` / `payments-gitops` | Squad: código e testes, configuração de deploy e referência aos artefatos promovidos. |

Mudanças no template são revisadas separadamente das solicitações da squad. Ações operacionais sobre stacks existentes pertencem às solicitações autorizadas da API, não a alterações arbitrárias do manifesto nem ao acesso direto ao runner.

## Capacidade atual e experiência planejada

O scaffolding genérico do Backstage e a entrega via Git já podem ser integrados à API IaCStack existente usando templates próprios. O plugin dedicado do IaC Stack para Backstage, incluindo visibilidade da frota e ações autorizadas Day 2 ou de aprovação, **é uma proposta**, não uma funcionalidade publicada na v0.5.0. Veja a [RFC-004](https://github.com/iacstack/iac-stack-controller/blob/main/docs/design/rfc-004-backstage-integration.md).

## Trade-offs

- **Vantagem:** capacidades descobertas e reutilizadas, com experiência consistente para desenvolvedores sem permissões diretas na cloud.
- **Custo:** manutenção do catálogo de templates, autorização, mapeamento de responsabilidade e integração de feedback. O portal não deve virar um segundo controller de infraestrutura.
- **Quando adotar:** comece com um template que gere um PR e acrescente visibilidade e operações autorizadas conforme a maturidade da plataforma.

## Aprofunde-se

[Entrega GitOps]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Conceitos de engenharia de plataforma]({{< relref "/docs/concepts/platform-engineering" >}}) · [API IaCStack]({{< relref "/docs/reference/iacstack-api" >}}) · [Aprovação e permissões]({{< relref "/docs/operations/approval" >}}) · [Documentação do Policy Gate](https://policygate.iacstack.io/pt/)

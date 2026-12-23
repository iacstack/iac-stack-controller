---
title: GitOps centralizado
description: Um cluster de gerenciamento para mudanças de infraestrutura governadas e entrega de aplicações.
weight: 10
---

Uma equipe de plataforma pode operar um único cluster de gerenciamento e administrar ambientes de workload separados a partir dele. Por exemplo, as squads de Cartões e Pagamentos declaram a infraestrutura de UAT e produção sem precisar manter seus próprios controllers ou plataformas de execução.

[![GitOps centralizado com caminhos separados para infraestrutura e aplicações]({{< site-asset "media/reference-architectures/01-platform-centralized.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/01-platform-centralized.pt-br.svg" >}})

RDS e S3 aparecem como exemplos de serviços da AWS; a topologia não depende de um provedor de cloud específico.

## Da solicitação à aplicação funcionando

1. A squad abre um pull request no repositório GitOps de infraestrutura, declarando a `IaCStack` desejada, a versão do módulo, os inputs e o alias de workflow registrado. O CI valida a declaração; a revisão e o merge registram a mudança aceita no Git.
2. O Argo CD lê a declaração aprovada e a sincroniza no cluster de gerenciamento. O IaC Stack Controller observa o recurso e coordena a execução com o Argo Workflows.
3. O workflow resolve o módulo e a identidade do destino, gera o plano, avalia as políticas ou a aprovação, aplica a mudança autorizada e informa o resultado. O runner acessa somente o ambiente e o backend definidos. Para decisões automatizadas de política, utilize o [IaC Policy Gate](https://policygate.iacstack.io/pt/).
4. Em paralelo, o código da aplicação segue seu próprio CI: testes, build e publicação de uma imagem versionada em um registry OCI. A pipeline de CI ou automação de release abre um PR no repositório GitOps de aplicações com o digest da imagem publicada.
5. Quando a infraestrutura necessária estiver pronta e as informações de conexão ou secrets estiverem disponíveis, promova o manifesto da aplicação. O Argo CD sincroniza o deployment no cluster de workload escolhido; o workload baixa a imagem do registry. Verifique a prontidão dos pods e teste o endpoint do serviço nesse ambiente antes de promover o mesmo digest para produção.

Fazer merge de um PR, sincronizar uma Application do Argo CD e aprovar um plano de infraestrutura são eventos diferentes. A plataforma pode exigir prontidão antes de promover a aplicação; o controller não ordena implicitamente deployments de aplicações independentes.

## Organização dos repositórios

Uma possível estrutura:

```text
platform-config/         # plataforma: aliases, workflows, políticas
iac-modules/             # plataforma: módulos reutilizáveis versionados
infra-gitops/            # solicitações das squads, revisão e governança
  cards/uat/
  cards/prd/
  payments/uat/
  payments/prd/
cards-api/               # squad: código, testes, build
apps-gitops/             # manifestos por ambiente e promoção de releases
  cards/uat/
  cards/prd/
  payments/uat/
  payments/prd/
```

Os caminhos são exemplos. Defina revisores e destinos permitidos por equipe e ambiente; fixe as versões de módulos e workflows. Mantenha o state do Terraform/OpenTofu em um backend explícito e use referências a secrets gerenciados em vez de gravar credenciais no Git. O CI não precisa acessar a API de produção para atualizar uma versão no Git.

## Trade-offs

| Vantagens | Pontos de atenção |
| --- | --- |
| Um local para atualizar os controllers, manter workflows e observar execuções. | Uma indisponibilidade do cluster de gerenciamento afeta os fluxos compartilhados de mudança e deploy. |
| Políticas reutilizáveis e regras de revisão padronizadas para várias squads. | O acesso entre contas ou projetos exige identidades restritas, conectividade e relações de confiança. |
| Histórico claro no Git das solicitações e decisões de deploy. | Monitore a capacidade do executor central; namespaces não isolam, por si só, a cloud ou o state. |

Use [AppProjects](https://argo-cd.readthedocs.io/en/stable/user-guide/projects/) para restringir os repositórios e destinos do Argo CD. Separe identidades dos runners, propriedade do state e permissões nos clusters de workload.

## Explore a integração

[Sincronizar uma IaCStack pelo Git]({{< relref "/docs/tutorials/sync-from-git" >}}) · [Execução multi-account]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) · [Integração Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) · [Dashboard de frota]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

Como referências complementares, veja as [boas práticas de repositórios do Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/best_practices/) e a arquitetura AWS de [provisionamento e bootstrap de clusters via GitOps](https://aws.amazon.com/blogs/containers/gitops-model-for-provisioning-and-bootstrapping-amazon-eks-clusters-using-crossplane-and-argo-cd/). Esses exemplos utilizam suas próprias ferramentas de infraestrutura; o desenho acima aplica princípios semelhantes ao IaC Stack.

O [estudo de caso da Meta na CNCF](https://www.cncf.io/case-studies/meta/) relata uma separação semelhante entre infraestrutura gerenciada pelo Terraform e entrega de aplicações com Argo em escala.

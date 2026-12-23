---
title: Hub-and-Spoke
description: Centralize o provisionamento de clusters e delegue a execução do dia a dia a cada domínio.
weight: 20
---

O modelo Hub-and-Spoke separa o ciclo de vida da base da plataforma da operação cotidiana dos workloads. O Hub provisiona e prepara os Spokes; cada Spoke possui seu próprio cluster de gerenciamento e destinos de workload para um domínio como Cartões ou Pagamentos.

[![Um Hub de gerenciamento provisiona Spokes dos domínios com Argo CD e IaC Stack locais]({{< site-asset "media/reference-architectures/02-platform-hub-spoke.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/02-platform-hub-spoke.pt-br.svg" >}})

RDS e S3 aparecem como exemplos de serviços da AWS; a topologia não depende de um provedor de cloud específico.

## Da solicitação à aplicação funcionando

1. A equipe de plataforma revisa um PR que solicita um novo domínio ou ambiente no repositório central. O Argo CD do Hub sincroniza as declarações `IaCStack` no cluster do Hub.
2. O IaC Stack cria um Workflow Argo a partir do template registrado. O runner provisiona a rede necessária, a base dos clusters e as identidades. O workflow aplica as políticas e aprovações configuradas antes de alterar recursos. O [IaC Policy Gate](https://policygate.iacstack.io/pt/) pode avaliar os planos de provisionamento antes do apply.
3. Um processo explícito de bootstrap registra o cluster provisionado, instala e configura o Argo CD, IaC Stack, Argo Workflows e demais componentes de segurança e observabilidade. O Hub precisa de um cluster existente ou inicializado separadamente; um cluster recém-criado precisa de conectividade e credenciais antes de receber deployments.
4. Com o Spoke pronto, a equipe do domínio faz commits de suas próprias intenções de infraestrutura e manifestos de aplicação. O Argo CD do Spoke sincroniza as declarações locais; o IaC Stack coordena os workflows locais e o runner do domínio provisiona os recursos das aplicações, como bancos de dados e storage.
5. O CI da aplicação executa testes, gera a imagem, publica em um registry OCI e abre um PR com o digest da imagem no repositório GitOps do domínio. Os revisores do domínio aprovam a promoção quando os recursos e as referências aos secrets estão disponíveis. O Argo CD do Spoke sincroniza o manifesto com o cluster de workload. Verifique a prontidão dos pods e teste o endpoint da aplicação nesse cluster.

O registro de clusters, instalação e transição entre Hub e Spoke pertencem ao workflow de bootstrap da plataforma. Esse não é um comportamento automático do IaC Stack Controller.

## Organização dos repositórios

```text
platform-config/           # equipe de plataforma
  hub/                     # declarações IaCStack da base
  blueprints/              # bootstrap de clusters versionado
  workflows/               # templates de execução protegidos
  policies/
cards-gitops/            # domínio Cartões
  uat/infra/
  uat/apps/
  prd/infra/
  prd/apps/
payments-gitops/         # domínio Pagamentos; mesmo padrão
cards-api/               # código e CI de um workload
```

Publique módulos e versões de bootstrap dos clusters separadamente das mudanças dos domínios. A equipe do Hub gerencia o ciclo de vida dos clusters; cada domínio mantém suas declarações e releases dentro dos limites aprovados. A plataforma pode criar Applications do Argo CD a partir dos clusters registrados e caminhos dos domínios, por exemplo usando ApplicationSets.

## Trade-offs

| Vantagens | Pontos de atenção |
| --- | --- |
| Uma base reproduzível para incluir domínios e clusters. | O bootstrap e o registro precisam de uma transição recuperável e de um responsável claro. |
| Um Spoke existente pode continuar operando localmente mesmo quando o Hub estiver indisponível, desde que suas dependências permaneçam acessíveis. | Cada Spoke adiciona controllers, atualizações e monitoramento à operação local. |
| Identidades locais por conta ou domínio limitam o alcance de mudanças nos workloads. | Dependências entre domínios exigem contratos explícitos, e padrões compartilhados precisam de promoção versionada. |

Evite a dupla propriedade: o Hub pode ser responsável pelo ciclo de vida de um cluster de workload, enquanto o Spoke cuida de workloads e infraestrutura específicos do domínio. Não deixe dois controllers gerenciarem o mesmo state Terraform ou recurso. Defina a política de ciclo de vida e revise a exclusão de um domínio separadamente.

## Explore a integração

[Execução multi-account]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [Registrar um workflow]({{< relref "/docs/tutorials/create-workflow" >}}) · [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) · [Integração Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) · [Observabilidade]({{< relref "/docs/operations/observability" >}}).

A [arquitetura de referência GitOps multi-cluster da AWS](https://aws.amazon.com/blogs/containers/part-1-build-multi-cluster-gitops-using-amazon-eks-flux-cd-and-crossplane/) ilustra uma separação semelhante entre gerenciamento e workloads, utilizando Flux e Crossplane. O artigo complementar de [onboarding de aplicações](https://aws.amazon.com/blogs/containers/part-3-multi-cluster-gitops-application-onboarding/) aborda a transição para as equipes dos domínios. O desenho acima é uma alternativa baseada em IaC Stack, não uma afirmação de que as organizações do exemplo utilizam o produto.

O [estudo de caso da Galaxy FinX na CNCF](https://www.cncf.io/case-studies/galaxy-finx/) é outro exemplo da combinação de Terraform e Argo CD para automatizar o bootstrap de clusters em escala.

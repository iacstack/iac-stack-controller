---
title: Distribuída por domínio
description: Clusters de gerenciamento independentes com padrões de plataforma versionados.
weight: 30
---

Em uma plataforma distribuída, cada domínio é responsável pelo cluster de execução e pelo processo de entrega dos seus ambientes. Uma equipe central de plataforma publica módulos compartilhados, templates de workflows, políticas e Golden Paths. O caminho de execução de cada domínio não exige um cluster de gerenciamento compartilhado.

[![Plataforma distribuída com padrões compartilhados e domínios de execução de Cartões e Pagamentos independentes]({{< site-asset "media/reference-architectures/03-platform-distributed.pt-br.svg" >}})]({{< site-asset "media/reference-architectures/03-platform-distributed.pt-br.svg" >}})

RDS e S3 aparecem como exemplos de serviços da AWS; a topologia não depende de um provedor de cloud específico.

## Da solicitação à aplicação funcionando

1. A plataforma publica versões revisadas dos módulos, runners, templates de workflows e políticas. Cada domínio promove as versões aprovadas nos seus ambientes no seu próprio ritmo.
2. A squad de Cartões solicita a mudança em um banco de dados ou storage com um PR no seu repositório de infraestrutura. O CI do domínio valida e seus revisores aprovam a declaração. O Argo CD local sincroniza a `IaCStack` no cluster gerenciado pelo domínio.
3. O IaC Stack coordena uma execução com a instalação local do Argo Workflows. O workflow avalia o alvo, o plano e as aprovações, aplica a mudança somente quando autorizada e verifica o resultado. O [IaC Policy Gate](https://policygate.iacstack.io/pt/) ajuda a aplicar políticas comuns mesmo com instalações independentes.
4. O CI testa o código e publica a imagem em um registry OCI. Um PR no repositório GitOps de aplicações do domínio fixa o digest para UAT. Faça o merge quando a infraestrutura e as referências de conexão estiverem prontas. O Argo CD do domínio sincroniza o Deployment e o workload baixa a imagem pelo digest.
5. Verifique a prontidão dos pods e teste o endpoint do serviço em UAT. Promova o digest testado para produção em outro PR. Os operadores monitoram os resultados de infraestrutura e aplicações e podem agregar métricas entre domínios; isso não substitui identidade e autorização no destino.

O domínio de Pagamentos segue o mesmo fluxo de forma independente. Um controller observa apenas a API Kubernetes da sua própria instalação; operações remotas na cloud são executadas pelo workflow com a identidade autorizada do destino, não por observação de stacks de outro cluster.

## Organização dos repositórios

```text
iac-modules/               # plataforma: versões promovidas
workflow-catalog/          # plataforma: versões de workflows e políticas
golden-paths/              # plataforma: scaffolding e manifestos
cards-infra/             # Cartões: solicitações IaCStack por ambiente
  uat/
  prd/
cards-apps/              # Cartões: manifestos de deployment
  uat/
  prd/
cards-api/               # Cartões: código e CI
payments-infra/          # Pagamentos: solicitações independentes
payments-apps/           # Pagamentos: histórico independente de releases
```

Os responsáveis pelo domínio consomem padrões aprovados, em vez de acompanhar uma branch compartilhada sem revisão. Permissões dos repositórios, identidades dos destinos e backends são independentes entre domínios ou ambientes. É possível usar uma instalação de gerenciamento por domínio ou por conta, conforme o isolamento necessário.

## Trade-offs

| Vantagens | Pontos de atenção |
| --- | --- |
| Uma falha no executor de um domínio não impede diretamente a execução de mudanças nos outros domínios. | Mais instalações exigem atualizações, monitoramento e gestão de compatibilidade de versões. |
| Cada equipe pode assumir suas decisões operacionais e seu cronograma de promoção. | Sem um catálogo compartilhado e promoção testada, os ambientes podem divergir dos padrões da plataforma. |
| Identidades dos destinos e state podem ser restritos aos ambientes sob responsabilidade do domínio. | Políticas e relatórios comuns exigem disciplina entre control planes independentes; a visão agregada não concede permissões entre domínios. |

Esse modelo é útil quando os domínios têm fronteiras distintas de compliance, propriedade de infraestrutura ou cadência de releases. Comece com um catálogo de plataforma pequeno, versionado e com regras explícitas de promoção, em vez de copiar e alterar manualmente os mesmos workflows em todos os domínios.

## Explore a integração

[Execução multi-account]({{< relref "/docs/tutorials/multi-account-execution" >}}) · [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}) · [Mantenha seus workflows seguros]({{< relref "/docs/tutorials/secure-workflows" >}}) · [Integração Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}) · [Dashboard de frota]({{< relref "/docs/tutorials/fleet-dashboard" >}}).

Como inspiração complementar, a [arquitetura de infraestrutura declarativa do Spotify](https://engineering.atspotify.com/2023/5/fleet-management-at-spotify-part-2-the-path-to-declarative-infrastructure) descreve clusters dedicados à infraestrutura, padrões compartilhados e identidade por repositório. É uma referência arquitetural, não uma afirmação de que o Spotify utiliza IaC Stack.

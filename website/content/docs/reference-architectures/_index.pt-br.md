---
title: Arquiteturas de referência
description: Explore topologias de plataforma e possibilidades de uso do IaC Stack Controller em arquiteturas reais.
weight: 24
---

O IaC Stack Controller se integra aos sistemas existentes de infraestrutura e entrega. Estes desenhos mostram **como os componentes podem trabalhar juntos**, sem impor uma topologia de plataforma ou exigir todas as integrações.

São duas perspectivas complementares: **onde a plataforma opera** e **para que o IaC Stack é utilizado**. Escolha uma topologia conforme a responsabilidade e o isolamento necessários; depois, combine-a com os casos de uso que fazem sentido para o seu time.

Os diagramas de referência usam Argo Workflows na execução. Com [Tekton]({{< relref "/docs/getting-started/tekton-kind" >}}), use Pipeline e PipelineRun nessa etapa. Quando aparece, o Argo CD entrega os manifestos.

## Engenharia de plataforma

| Arquitetura | Quando considerar |
| --- | --- |
| [GitOps centralizado]({{< relref "/docs/reference-architectures/platform/centralized" >}}) | Um time de plataforma gerencia infraestrutura e aplicações de várias squads e ambientes. |
| [Hub-and-Spoke]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) | Um hub provisiona e prepara os clusters de domínio, que operam localmente. |
| [Plataforma distribuída]({{< relref "/docs/reference-architectures/platform/distributed" >}}) | Domínios precisam de execução, acesso e agendas de upgrade independentes, com padrões compartilhados. |

## Casos de uso do IaC Stack

| Arquitetura | O que demonstra |
| --- | --- |
| [Terraform / OpenTofu]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) | Provisionamento governado, aprovação, verificação e detecção de drift. |
| [Terraform / OpenTofu + Ansible]({{< relref "/docs/reference-architectures/patterns/terraform-ansible" >}}) | Provisionamento e configuração em um workflow composto ou conectados por dependências e outputs confiáveis. |
| [Operações de Day 2]({{< relref "/docs/reference-architectures/patterns/day2" >}}) | Execução de playbooks, scripts e CLIs reutilizáveis em recursos existentes. |
| [Autosserviço com Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) | [Plugin do Backstage v0.5.0](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.5.0) · GitOps e controles de acesso |
| [Event-Driven e OnDemand]({{< relref "/docs/reference-architectures/patterns/event-driven" >}}) | Um adaptador autenticado converte um alerta ou webhook em uma solicitação de execução individual. |

Selecione um diagrama para abri-lo em tamanho completo. Os diagramas são exemplos conceituais de arquitetura, não uma matriz de certificação de ambientes. Cada página explica o fluxo, os repositórios, as responsabilidades, os trade-offs e fornece links para os guias de implementação. Os nomes de repositórios e recursos de cloud são ilustrativos.

Por exemplo, uma equipe que adota a [topologia Hub-and-Spoke]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) pode publicar um [template do Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) que abre um PR de banco de dados no repositório de um spoke. O [workflow Terraform ou OpenTofu]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) do spoke provisiona o banco com a identidade do domínio.

## Princípios comuns

- O Git guarda a configuração desejada, não o state do motor nem credenciais em texto aberto.
- O Argo CD entrega manifestos; o IaC Stack Controller coordena as tentativas de infraestrutura; o Argo Workflows executa o workflow escolhido.
- A governança depende do workflow e das permissões no destino. O [IaC Policy Gate](https://policygate.iacstack.io/pt/) é uma integração opcional para avaliar políticas.
- Sincronizar o manifesto não significa que a infraestrutura convergiu ou que a aplicação está saudável. Observe cada camada separadamente.

Comece pela [arquitetura do controller]({{< relref "/docs/architecture" >}}), pelas [identidades e permissões]({{< relref "/docs/operations/rbac-identity" >}}) e pelo [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) para compreender as fronteiras de implementação.

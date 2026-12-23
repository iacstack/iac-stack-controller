---
title: Padrões de uso do IaC Stack
description: Cinco arquiteturas de referência para provisionamento, configuração e operação de infraestrutura.
weight: 20
---

O mesmo IaC Stack Controller pode coordenar workflows para diferentes atividades de infraestrutura. Estes cinco modelos mostram como conectar a declaração Kubernetes, os repositórios, as ferramentas de execução e a visibilidade operacional. Eles podem ser combinados com qualquer uma das [topologias de plataforma]({{< relref "/docs/reference-architectures/platform" >}}).

| Padrão | Quando usar |
| --- | --- |
| [Terraform / OpenTofu]({{< relref "/docs/reference-architectures/patterns/terraform-opentofu" >}}) | Provisionar e verificar recursos continuamente, preservando módulos, state e governança. |
| [Terraform / OpenTofu + Ansible]({{< relref "/docs/reference-architectures/patterns/terraform-ansible" >}}) | Provisionar um recurso e depois configurá-lo e verificá-lo de forma independente. |
| [Operações Day 2]({{< relref "/docs/reference-architectures/patterns/day2" >}}) | Executar rotinas agendadas ou solicitadas com Ansible, shell ou CLI. |
| [Autosserviço com Backstage]({{< relref "/docs/reference-architectures/patterns/self-service" >}}) | Oferecer um catálogo e um fluxo governado sem compartilhar credenciais da cloud. |
| [Operações orientadas a eventos]({{< relref "/docs/reference-architectures/patterns/event-driven" >}}) | Transformar eventos externos em solicitações autenticadas e rastreadas individualmente. |

São arquiteturas de referência, não procedimentos de instalação nem afirmações de que todas as implantações ilustradas foram homologadas. Os [Guias]({{< relref "/docs/tutorials" >}}) e [Laboratórios]({{< relref "/docs/labs" >}}) oferecem os pontos de partida práticos.

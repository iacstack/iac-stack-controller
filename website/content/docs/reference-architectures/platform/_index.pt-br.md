---
title: Engenharia de plataforma
linkTitle: Engenharia de plataforma
description: Topologias de referência para organizar GitOps, clusters de execução e equipes.
weight: 10
---

Estas três arquiteturas de referência mostram formas diferentes de organizar uma plataforma interna com IaC Stack e Argo CD. Comece pela responsabilidade das equipes e pela necessidade de isolamento entre ambientes. A partir daí, defina onde os controllers e workflows serão executados.

| Arquitetura | Quando faz sentido |
| --- | --- |
| [GitOps centralizado]({{< relref "/docs/reference-architectures/platform/centralized" >}}) | Uma equipe de plataforma gerencia a execução de infraestrutura e a entrega de aplicações em vários ambientes. |
| [Hub-and-Spoke]({{< relref "/docs/reference-architectures/platform/hub-and-spoke" >}}) | Uma plataforma central provisiona a infraestrutura dos domínios, enquanto cada spoke gerencia seus workloads e recursos locais. |
| [Plataforma distribuída]({{< relref "/docs/reference-architectures/platform/distributed" >}}) | Os domínios precisam de autonomia operacional e isolamento de falhas, com padrões compartilhados de plataforma. |

Os caminhos de entrega de aplicações e infraestrutura têm responsabilidades distintas. O Argo CD sincroniza declarações no Kubernetes; o IaC Stack coordena o ciclo de vida das intenções de infraestrutura; o Argo Workflows executa o workflow selecionado. O Git pode receber os dois tipos de declaração, mas um manifesto sincronizado não significa que seu recurso já foi criado na cloud.

São padrões de desenho ilustrativos, não uma distribuição de plataforma pronta. Escolha a topologia conforme suas equipes, modelo de acesso e necessidades de operação. A [arquitetura do produto]({{< relref "/docs/architecture" >}}) explica as responsabilidades de cada componente.

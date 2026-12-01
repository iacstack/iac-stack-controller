---
title: O que é o IaC Stack Controller?
linkTitle: O que é o IaC Stack?
description: Entenda o propósito do controller e como ele trabalha com suas pipelines.
weight: 5
---

O IaC Stack Controller permite gerenciar infraestrutura pela API do Kubernetes. Você declara uma `IaCStack` com a fonte do código IaC, seus inputs e o workflow registrado que vai executá-lo. O controller reconcilia essa declaração conforme o estado desejado muda.

O **controller** coordena quando executar, avalia dependências, agenda checagens de drift e registra o resultado de cada tentativa na stack. O **Argo Workflows** executa a pipeline escolhida. É nela que sua equipe define como planejar, revisar, aplicar e verificar uma mudança.

Você pode adotar o controller reaproveitando módulos Terraform ou OpenTofu, state e a lógica de execução que sua equipe já usa. A mesma API serve para um workflow direto ou para um com política e aprovação manual.

[Primeiros passos]({{< relref "/docs/getting-started" >}}) · [Como funciona]({{< relref "/docs/how-it-works" >}})

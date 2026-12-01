---
title: O que é o IaC Stack Controller?
linkTitle: O que é o IaC Stack?
description: Entenda os componentes do produto e os fluxos de criação, detecção e correção de drift.
weight: 5
---

O **IaC Stack Controller** dá à infraestrutura declarada em Terraform ou OpenTofu um ciclo de vida no Kubernetes. Você cria uma `IaCStack` informando a origem do código, os inputs e a pipeline que deve executar. A declaração continua na API depois que a pipeline termina. O controller acompanha esse estado desejado e coordena novas execuções quando a intenção muda ou chega a hora de checar drift.

## Os componentes principais

O Kubernetes aprende o tipo `IaCStack` por meio de uma CustomResourceDefinition, ou CRD. Cada stack é uma instância desse tipo.

![Arquitetura do IaC Stack Controller, da API do Kubernetes até a execução com Argo Workflows e Terraform ou OpenTofu]({{< site-asset "diagrams/architecture.svg" >}})

| Componente | O que faz |
| --- | --- |
| **CRD `IaCStack`** | Adiciona à API do Kubernetes um tipo para declarar a fonte, os inputs, o workflow e as regras de ciclo de vida da stack. Você acompanha o resultado no status desse recurso. |
| **Controller em Go** | Observa as stacks, avalia dependências e suspensão, agenda execuções e checagens de drift e registra os resultados. |
| **Argo Workflows** | É o motor de workflow. Executa a pipeline escolhida, coordena os passos, os Pods e as aprovações configuradas pela equipe. |
| **Sua pipeline** | Define como resolver a fonte e o backend, gerar o plano, avaliar política, pedir aprovação e aplicar com Terraform ou OpenTofu. |

O operador cadastra as pipelines como integrações. Uma stack escolhe uma delas com `spec.workflowRef.name`. Você pode usar um workflow de exemplo ou registrar uma pipeline própria com as imagens, etapas e controles da sua equipe. [Configuração de workflows no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Responsabilidades por componente]({{< relref "/docs/architecture" >}})

## Três fluxos no dia a dia

| Fluxo | O que acontece |
| --- | --- |
| **Criar ou atualizar** | O controller inicia uma tentativa para a nova intenção. O workflow executa validate e plan, passa pelos controles configurados e aplica o plano quando permitido. |
| **Detectar drift** | No intervalo configurado, o controller agenda uma checagem. O workflow compara o estado desejado com o recurso atual e pode reportar uma diferença, como uma alteração feita no console. |
| **Corrigir drift** | Se a política permitir, o workflow corrige automaticamente e verifica o resultado. Uma política que exige revisão mantém a alteração pendente até a aprovação. |

Imagine uma stack declarando três instâncias. Na criação, a pipeline calcula o plano e cria as três. Se alguém remover uma delas fora do IaC, a próxima checagem pode detectar a diferença. Um workflow governado pode restaurar a instância automaticamente ou pausar para que a equipe revise o plano de correção.

[Primeiros passos]({{< relref "/docs/getting-started" >}}) · [Como funciona]({{< relref "/docs/how-it-works" >}}) · [Drift com OPA]({{< relref "/docs/tutorials/opa-governance" >}})

---
title: O que é o IaC Stack Controller?
linkTitle: O que é o IaC Stack Controller?
description: Entenda os componentes do produto e os fluxos de criação, detecção e correção de drift.
weight: 1
---

O **IaC Stack Controller acompanha a infraestrutura que você declara no Kubernetes**, mesmo depois que o Terraform termina. Na `IaCStack`, você informa o código, os inputs e o workflow que vai rodar. O controller observa essa declaração e coordena uma nova execução quando ela muda ou chega a hora de checar drift.

## Por que usar?

Uma pipeline de CI tradicional termina após o apply. O IaC Stack Controller acrescenta uma declaração persistente no Kubernetes e um ciclo de reconciliação ao redor dessa automação. Você mantém código IaC, backend e regras de execução, podendo escolher um workflow diferente por stack. O produto não substitui Terraform, não é um backend de state, um provider de nuvem nem uma pipeline fixa de plan/apply. A integração de execução atual é Argo Workflows; workflows do GitHub Actions precisam ser adaptados, não cadastrados diretamente.

O operador de plataforma instala o controller e registra templates confiáveis. O autor do workflow cria o runner e a pipeline. O consumidor seleciona um alias e fornece inputs sem reconstruir essa automação.

## Os componentes principais

O Kubernetes aprende o tipo `IaCStack` por meio de uma CustomResourceDefinition, ou CRD. Cada stack é uma instância desse tipo.

| Componente | O que faz |
| --- | --- |
| **CRD `IaCStack`** | Adiciona à API do Kubernetes um tipo para declarar a fonte, os inputs, o workflow e as regras de ciclo de vida da stack. Você acompanha o resultado no status desse recurso. |
| **Controller em Go** | Observa as stacks, avalia dependências e suspensão, agenda execuções e checagens de drift e registra os resultados. |
| **Argo Workflows** | É o motor de workflow. Executa a pipeline escolhida, coordena os passos, os Pods e as aprovações configuradas pela equipe. |
| **Runner** | É o container que executa os scripts e ferramentas escolhidos no workflow. |
| **Sua pipeline** | Define como resolver a fonte e o backend, gerar o plano, avaliar política, pedir aprovação e aplicar com Terraform ou OpenTofu. |

O operador cadastra as pipelines como integrações. Uma stack escolhe uma delas com `spec.workflowRef.name`. Você pode usar um workflow de exemplo ou registrar uma pipeline própria com as imagens, etapas e controles da sua equipe. [Configuração de workflows no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Responsabilidades por componente]({{< relref "/docs/architecture" >}})

## Como funciona {#how-it-works}

{{< execution-flow >}}

O controller recebe a intenção e inicia uma execução no Argo a partir do `WorkflowTemplate` registrado. O template define a ordem das etapas, a imagem do runner e os scripts. A pipeline lê a intenção e publica o resultado; o controller acompanha o Workflow e atualiza o status da stack. Se houver aprovação manual, o Argo pausa para a pessoa decidir. A autorização técnica do controller, quando habilitada, é uma verificação separada da tentativa antes do apply.

O binário em Go `iacstack` ajuda a pipeline a ler a intenção e produzir o resultado no formato esperado pelo controller. Você pode trocar a imagem, as ferramentas e as etapas. O contrato é o que mantém essa integração funcionando.

[Acompanhe uma execução em detalhe]({{< relref "/docs/how-it-works" >}}) · [Workflow no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Contrato e CLI]({{< relref "/docs/reference/execution-contract" >}})

## Três fluxos no dia a dia

| Fluxo | O que acontece |
| --- | --- |
| **Criar ou atualizar** | O controller inicia uma tentativa para a nova intenção. O workflow executa validate e plan, passa pelos controles configurados e aplica o plano quando permitido. |
| **Detectar drift** | No intervalo configurado, o controller agenda uma checagem. O workflow compara o estado desejado com o recurso atual e pode reportar uma diferença, como uma alteração feita no console. |
| **Corrigir drift** | Se a política permitir, o workflow corrige automaticamente e verifica o resultado. Uma política que exige revisão mantém a alteração pendente até a aprovação. |

Imagine uma stack declarando três instâncias. Na criação, a pipeline calcula o plano e cria as três. Se alguém remover uma delas fora do IaC, a próxima checagem pode detectar a diferença. Um workflow governado pode restaurar a instância automaticamente ou pausar para que a equipe revise o plano de correção.

[Primeiros passos]({{< relref "/docs/getting-started" >}}) · [Experimente no Kind]({{< relref "/docs/getting-started/quickstart" >}})

Explore [Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) e [Integração com Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}}) para entender como essa interface se encaixa em GitOps, Backstage e plataformas internas.

---
title: O que é o IaC Stack Controller?
linkTitle: O que é o IaC Stack Controller?
description: Entenda os componentes do produto e os fluxos de criação, detecção e correção de drift.
weight: 1
---

O IaC Stack Controller é um controller Kubernetes escrito em Go para orquestrar o provisionamento de infraestrutura e as operações de Day 2. Ele estende a API do Kubernetes com o recurso `IaCStack`, observa a intenção declarada e coordena sua reconciliação por meio dos workflows executados pelo Argo Workflows.

Uma pipeline de Terraform ou OpenTofu consegue criar infraestrutura. O desafio de Platform Engineering é oferecer uma forma comum de pedir mudanças e acompanhar o resultado, sem que cada time precise montar e operar sua própria pipeline. E o apply, por si só, não acompanha se a infraestrutura continua igual ao que foi pedido.

O IaC Stack liga essas duas partes por meio de um contrato comum de execução. Uma `IaCStack` registra a intenção no Kubernetes e mostra ali o resultado. O controller coordena as execuções elegíveis; o Argo Workflows roda o workflow registrado. O workflow pode provisionar com Terraform ou OpenTofu, manter configurações com Ansible ou executar scripts de Day 2. Um agendamento ou um pedido de reconciliação pela API do Kubernetes pode disparar uma execução, sem pular as políticas nem as aprovações configuradas.

## Em dois minutos

- **O que faz:** permite declarar, reconciliar e acompanhar mudanças de infraestrutura pelo Kubernetes.
- **O que instalar:** IaC Stack Controller e Argo Workflows no Kubernetes. O Argo Workflows é o motor de execução suportado; Argo CD é opcional. Você pode usar seu cluster Kubernetes existente; o quickstart local descartável não exige conta em nuvem.
- **O que você mantém:** módulos, backend de state e scripts existentes. GitHub Actions ou GitLab CI podem pedir reconciliação se autorizados, mas não são motores de execução do IaC Stack. Adapte as etapas para um WorkflowTemplate do Argo, sem migrar o state.

[Rode a primeira stack no Kubernetes]({{< relref "/docs/getting-started/helm" >}}) · [Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}})

## Por que usar?

O time de plataforma mantém os módulos, o backend de state e as regras de execução. Quem pede infraestrutura informa os inputs e escolhe um workflow cadastrado, sem recriar essa automação. O workflow pode aplicar direto, esperar revisão ou consultar uma política. Se uma checagem de drift encontrar uma mudança feita por fora, o workflow define se vai reportar, pedir aprovação ou corrigir a diferença.

## O que ele não substitui

- **Suas ferramentas e seu state.** O IaC Stack coordena a reconciliação e registra o resultado. Terraform ou OpenTofu continua gerenciando a infraestrutura com o próprio backend. Seu time mantém os módulos, o state e a configuração de locking.
- **Seu motor de workflow ou CI de uso geral.** O Argo Workflows executa a pipeline registrada e segue as políticas e aprovações que você configurou. Dá pra reaproveitar scripts do GitHub Actions, mas é preciso adaptar o workflow para o Argo. Se você só precisa rodar CI num pull request ou não pode usar Argo Workflows, o IaC Stack não é a melhor opção hoje.

## Os componentes principais

O Kubernetes aprende o tipo `IaCStack` por meio de uma CustomResourceDefinition, ou CRD. Cada stack é uma instância desse tipo.

| Componente | O que faz |
| --- | --- |
| **CRD `IaCStack`** | Adiciona à API do Kubernetes um tipo para declarar a fonte, os inputs, o workflow e as regras de ciclo de vida da stack. Você acompanha o resultado no status desse recurso. |
| **Controller em Go** | Observa as stacks, avalia dependências e suspensão, agenda execuções e checagens de drift e registra os resultados. |
| **Argo Workflows** | É o motor de workflow. Executa a pipeline escolhida, coordena os passos, os Pods e as aprovações configuradas pela equipe. |
| **Runner** | É o container que executa os scripts e ferramentas escolhidos no workflow. |
| **Sua pipeline** | Define as etapas, os controles de política e aprovação, as ferramentas e as saídas. Uma pipeline de Terraform ou OpenTofu pode resolver a fonte e o backend, planejar e aplicar. |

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
| **Detectar drift** | O controller agenda a checagem pelo intervalo ou cron configurado. O workflow compara o estado desejado com o recurso atual e pode reportar uma diferença, como uma alteração feita no console. |
| **Corrigir drift** | Se a política permitir, o workflow corrige automaticamente e verifica o resultado. Uma política que exige revisão mantém a alteração pendente até a aprovação. |

Imagine uma stack declarando três instâncias. Na criação, a pipeline calcula o plano e cria as três. Se alguém remover uma delas fora do IaC, a próxima checagem pode detectar a diferença. Um workflow governado pode restaurar a instância automaticamente ou pausar para que a equipe revise o plano de correção.

**Próximo passo: [Crie sua primeira stack no Kubernetes]({{< relref "/docs/getting-started" >}}).**

Explore [Kubernetes API-first]({{< relref "/docs/concepts/kubernetes-api-first" >}}) e [Integração com Platform Engineering]({{< relref "/docs/concepts/platform-engineering" >}}) para entender como essa interface se encaixa em GitOps, Backstage e plataformas internas.

O IaC Stack ainda é pré-1.0: avalie a compatibilidade da API e dos workflows antes de adotá-lo em produção.

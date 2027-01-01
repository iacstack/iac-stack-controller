---
title: O que é o IaC Stack Controller?
linkTitle: O que é o IaC Stack Controller?
description: Entenda os componentes do produto e os fluxos de criação, detecção e correção de drift.
weight: 1
---


Um time precisa de um ambiente. Você já tem o módulo que cria esse ambiente. Quem pode pedir a execução? Onde o time vê se falta uma aprovação? Uma semana depois, como saber se o ambiente ainda corresponde ao pedido?

O IaC Stack é uma central de controle open source para infraestrutura no Kubernetes. O time declara uma `IaCStack` com o workflow e os parâmetros. O controller confere as dependências, coordena cada tentativa e registra o resultado no mesmo recurso. O workflow executa seu módulo, playbook ou script e verifica o efeito da operação.

Precisa entregar um ambiente inteiro? A plataforma pode reunir várias Stacks em uma oferta de catálogo. O time envia uma única `IaCStackComposition` com os parâmetros da oferta. O Controller cria as Stacks filhas e mostra o andamento do pedido. [Experimente com dois serviços no Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

## Comece com uma automação

1. **Integre o workflow.** O time de plataforma registra um `WorkflowTemplate` do Argo ou uma `Pipeline` do Tekton. Um [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) define entradas e resultados. O time escolhe as ferramentas, a identidade do runner e as verificações.
2. **Abra o acesso ao time.** Envie a stack com `kubectl` ou use Argo CD ou Flux para sincronizar o manifesto pelo Git. Quem tiver permissão pode solicitar uma operação e acompanhá-la pela [CLI]({{< relref "/docs/reference/operator-cli" >}}).
3. **Defina o que acontece depois.** Faça manutenção [sob demanda]({{< relref "/docs/reference/run-requests" >}}) ou [agende a reconciliação]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) para detectar drift. Comece com checagens somente de leitura e adicione uma revisão ou uma janela para correções periódicas quando precisar.

[Teste uma stack local]({{< relref "/docs/getting-started/quickstart" >}}) · [Integre um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) · [Avalie a adoção]({{< relref "/docs/tutorials/evaluating-adoption" >}})

## Quem cuida de cada parte?

- **Suas ferramentas e seu state.** O IaC Stack coordena a reconciliação e registra o resultado. Terraform ou OpenTofu continua gerenciando a infraestrutura com o próprio backend. Seu time mantém os módulos, o state e a configuração de locking.
- **Seu motor de workflow ou CI de uso geral.** O motor executa a pipeline registrada. Argo Workflows é o padrão. Tekton Pipelines é suportado por meio de perfis autorizados configurados explicitamente. Para reaproveitar scripts do GitHub Actions, adapte a execução ao contrato da IaCStack. Mantenha a CI de pull requests na sua plataforma.

## Os componentes principais

O Kubernetes aprende o tipo `IaCStack` por meio de uma CustomResourceDefinition, ou CRD. Cada stack é uma instância desse tipo.

| Componente | O que faz |
| --- | --- |
| **CRD `IaCStack`** | Adiciona à API do Kubernetes um tipo para declarar a fonte, os inputs, o workflow e as regras de ciclo de vida da stack. Você acompanha o resultado no status desse recurso. |
| **Controller em Go** | Observa as stacks, avalia dependências e suspensão, agenda execuções e checagens de drift e registra os resultados. |
| **Argo Workflows** | Executa um Workflow a partir de um WorkflowTemplate. Uma etapa de suspensão aguarda a revisão. |
| **Tekton Pipelines** | Executa uma Pipeline como PipelineRun. As TaskRuns publicam resultados. Um CustomRun aguarda a decisão. |
| **Runner** | É o container que executa os scripts e ferramentas escolhidos no workflow. |
| **Sua pipeline** | Define as etapas, os controles de política e aprovação, as ferramentas e as saídas. Uma pipeline de Terraform ou OpenTofu pode resolver a fonte e o backend, planejar e aplicar. |

O operador cadastra as pipelines como integrações. Uma stack escolhe uma delas com `spec.workflowRef.name`. Você pode usar um workflow de exemplo ou registrar uma pipeline própria com as imagens, etapas e controles da sua equipe. [Configuração de workflows no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}}) · [Papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) · [Responsabilidades por componente]({{< relref "/docs/architecture" >}})

## Como funciona {#how-it-works}

{{< execution-flow >}}

O controller resolve `workflowRef.name` por um alias estático ou um perfil autorizado. O motor escolhido executa as etapas. Nos guias manuais, a pessoa revisa e aprova o plano exato. O controller confere a autorização e o runner obtém o claim antes de alterar o recurso.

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

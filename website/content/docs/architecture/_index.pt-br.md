---
title: Arquitetura
description: Entenda intenção, orquestração, execução e propriedade do state.
weight: 23
---

A `IaCStack` é uma declaração persistente na API do Kubernetes. O IaC Stack Controller reconcilia esse recurso por um alias registrado. Argo Workflows é o padrão. A v0.6.0 também oferece Tekton Pipelines como opção experimental. O mesmo cluster pode ter vários aliases com pipelines e permissões diferentes.

![Arquitetura da intenção no Kubernetes até a execução com Argo Workflows e Terraform ou OpenTofu]({{< site-asset "diagrams/architecture.pt-br.svg" >}}?rev=2)

As setas contínuas mostram o caminho da intenção e da execução. As tracejadas mostram o resultado voltando pelo Argo e o controller atualizando o status da stack. O adapter Argo faz parte do controller, não é um serviço instalado à parte.

A figura representa o perfil padrão com Argo e mostra Terraform/OpenTofu como exemplo de execução. Um workflow registrado também pode usar Ansible ou scripts próprios; o controller não instala nem executa esses motores. Gatilhos por intervalo, cron ou pedido pela API entram no mesmo ciclo.

## Separação de responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| API do Kubernetes e `IaCStack` | Guardar a revisão desejada, os inputs, o alias, a política de ciclo de vida e o status. GitOps pode entregar o manifesto. |
| IaC Stack Controller | Avaliar dependências, suspensão, tentativas e agenda de drift. Coordenar a execução ativa, validar a autorização e registrar o status. |
| Contrato de execução e adapter Argo | Transportar a intenção e correlacionar fonte resolvida, vínculo, progresso, autorização e resultado com a tentativa correta. |
| Argo Workflows | Orquestrar o WorkflowTemplate selecionado, seus Pods, outputs e etapas de aprovação. |
| Workflow e runner | Resolver fonte, alvo, identidade e backend. Validar, planejar, aplicar governança, executar e verificar o resultado. |
| Terraform ou OpenTofu e backend | Calcular e aplicar a mudança. Manter o state e usar o lock oferecido pelo backend configurado. |

## Limites de consumo, registro e evidência

Uma pessoa, controller GitOps, portal Backstage ou integração de eventos usa a API do Kubernetes com permissões próprias. A CLI opcional do operador não executa Terraform; a CLI do runner fornece evidências dentro do workflow. O catálogo de aliases é hoje configuração estática Helm da plataforma, não um CRD separado. O motor orquestra o runner, o backend de IaC detém state e locking, e um repositório de artifacts separado preserva os arquivos de revisão. Revisores precisam de acesso autorizado à evidência, não da identidade cloud do runner.

O trigger identifica por que a execução começou, `sequence` identifica a execução e `attempt` identifica tentativas técnicas. A capacidade de check somente leitura é diferente de reconciliação periódica. Os testes de campo da v0.6.0 mostram que editar a agenda pode disparar GitOps e que um pedido individual pode ser seguido por outra reconciliação da base. [Inspeção de drift]({{< relref "/docs/tutorials/drift-inspection" >}}) e [inspeção de pedido individual]({{< relref "/docs/tutorials/event-run-inspection" >}}) descrevem esses limites. Um catálogo dinâmico e a separação entre agenda e identidade de intenção permanecem propostas.

## Seleção do motor na v0.6.0

A equipe da plataforma associa o alias a um namespace de execução, uma ServiceAccount e uma definição. No Argo, o adapter cria um Workflow a partir de um WorkflowTemplate. No Tekton, verifica a especificação aprovada da Pipeline e observa a PipelineRun e suas TaskRuns. Para revisão humana, uma CustomRun aguarda a mesma `IaCStackApproval` tratada pelo controller. A espera dispensa pod de runner. Um auxiliar de armazenamento pode permanecer ativo. Instalações só com Tekton dispensam Argo. O perfil misto precisa dos CRDs e das permissões dos dois motores.

No modo contínuo, a stack pode monitorar drift por intervalo ou Cron. A janela vale apenas para o início da remediação periódica e seus retries. Integrações compatíveis continuam a detecção. Alterações declarativas, pedidos explícitos, OnDemand e Destroy mantêm a própria governança. Uma checagem de dependência pode diagnosticar diferenças sem iniciar Apply.

[Controles e migração]({{< relref "/docs/reference/qualification-v060" >}}) · [Pedidos e evidências]({{< relref "/docs/reference/iacstack-api" >}})

## Adoção de infraestrutura existente

Identifique quem escreve nos recursos e na chave de backend. Registre a linhagem, verifique o plano sem aplicar e interrompa o escritor anterior antes de permitir uma mutação. Preserve o state e confira o resultado real. Portais e automações usam a mesma API com permissões próprias.

## Da declaração ao apply com Argo

1. O controller recebe uma mudança, um pedido de reconciliação ou um horário de drift. Ele usa o alias, o nome pelo qual a stack escolhe seu WorkflowTemplate.
2. O adapter entrega a intenção ao Argo. O workflow informa qual revisão Git realmente usou e qual destino e state vai operar.
3. O workflow produz o plano e avalia política ou aprovação. Se a autorização técnica estiver habilitada, ele pede permissão ao controller e confirma que pode aplicar naquela tentativa, imediatamente antes do apply. Isso não substitui aprovação humana.
4. O workflow verifica o resultado. O controller registra o desfecho e avalia o próximo evento do ciclo de vida.

[Detalhes de autorização técnica, grant e claim]({{< relref "/docs/reference/execution-contract" >}}).

O plano aprovado pertence ao workflow. Restrinja o acesso, confira a integridade e invalide a aprovação quando a intenção mudar. O controller mantém uma tentativa ativa por stack. O backend precisa de proteção própria para o state, com um único escritor por destino.

## Fronteiras de instalação

O Argo Workflows tem sua própria release Helm. O controller é instalado à parte. Um workflow pode rodar em um namespace dedicado observado pelo Argo, com uma ServiceAccount limitada ao alvo e ao state. A imagem base do controller e a imagem do runner são artefatos distintos. O WorkflowTemplate define a imagem usada em cada etapa.

[Como funciona]({{< relref "/docs/how-it-works" >}}) · [Operação]({{< relref "/docs/operations" >}}) · [Referência de execução]({{< relref "/docs/reference/execution-contract" >}}) · [Como configurar workflows no Argo]({{< relref "/docs/how-it-works/argo-workflows" >}})

[Observabilidade: métricas, saúde do processo e alertas opcionais]({{< relref "/docs/operations/observability" >}}).

## Arquiteturas de referência

[Explore oito arquiteturas de referência]({{< relref "/docs/reference-architectures" >}}): topologias de plataforma, provisionamento governado, Day 2, autosserviço e workflows orientados a eventos.

## Fronteiras de execução

GitOps, drift agendado e requests individuais são gatilhos distintos. Um gatilho não é autorização. Aprovação humana, avaliação de políticas e claim técnico são controles separados. O catálogo atual de aliases no Helm é configuração da instalação: substituir sua lista pode remover aliases existentes. Um catálogo dinâmico e identidades operacionais e de intenção separadas são propostas, não capacidades atuais.

```text
GitOps / DriftCheck / RunRequest
              |
       IaC Stack Controller
              |
       Workflow registrado
              |
       Plan -> Governança -> Claim -> Apply -> Verificação
              |
       Resultado -> Status da Stack / Request
```

Fluxo conceitual de um workflow de mutação com autorização habilitada; planos sem mudanças ou rejeitados não precisam de apply.

---
title: Arquitetura
description: Entenda intenção, orquestração, execução e propriedade do state.
weight: 23
---

A `IaCStack` é uma declaração persistente na API do Kubernetes. O IaC Stack Controller reconcilia esse recurso e delega cada execução a um WorkflowTemplate registrado no Argo. O mesmo cluster pode ter vários aliases com pipelines e permissões diferentes.

![Arquitetura da intenção no Kubernetes até a execução com Argo Workflows e Terraform ou OpenTofu]({{< site-asset "diagrams/architecture.pt-br.svg" >}}?rev=2)

As setas contínuas mostram o caminho da intenção e da execução. As tracejadas mostram o resultado voltando pelo Argo e o controller atualizando o status da stack. O adapter Argo faz parte do controller, não é um serviço instalado à parte.

A figura mostra Terraform/OpenTofu como exemplo de execução. Um workflow registrado também pode usar Ansible ou scripts próprios; o controller não instala nem executa esses motores. Gatilhos por intervalo, cron ou pedido pela API entram no mesmo ciclo.

## Separação de responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| API do Kubernetes e `IaCStack` | Guardar a revisão desejada, os inputs, o alias, a política de ciclo de vida e o status. GitOps pode entregar o manifesto. |
| IaC Stack Controller | Avaliar dependências, suspensão, tentativas e agenda de drift. Coordenar a execução ativa, validar a autorização e registrar o status. |
| Contrato de execução e adapter Argo | Transportar a intenção e correlacionar fonte resolvida, vínculo, progresso, autorização e resultado com a tentativa correta. |
| Argo Workflows | Orquestrar o WorkflowTemplate selecionado, seus Pods, outputs e etapas de aprovação. |
| Workflow e runner | Resolver fonte, alvo, identidade e backend. Validar, planejar, aplicar governança, executar e verificar o resultado. |
| Terraform ou OpenTofu e backend | Calcular e aplicar a mudança. Manter o state e usar o lock oferecido pelo backend configurado. |

## Da declaração ao apply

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

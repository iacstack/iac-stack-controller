---
title: Arquitetura
description: Entenda intenção, orquestração, execução e propriedade do state.
weight: 23
---

A `IaCStack` declara a intenção na API Kubernetes. A v0.8.5 aceita um alias estático ou uma definição selecionada pelo nome em um perfil autorizado pela plataforma. Argo Workflows é o padrão. Tekton Pipelines é uma alternativa suportada, selecionada explicitamente.

{{< architecture-diagram >}}

Siga as setas contínuas da stack até o runner. Cada execução usa um motor. As setas tracejadas mostram o retorno do resultado para a stack. Os dois adaptadores fazem parte do controller.

O runner do exemplo usa Terraform ou OpenTofu. Outros workflows podem usar Ansible ou scripts. [Cron e janelas de correção]({{< relref "/docs/tutorials/reconciliation-triggers" >}}#windows) controlam etapas diferentes do ciclo de vida.

## Onde entra a Composition?

O diagrama mostra a execução de uma Stack. Com **Composition** habilitada, o fluxo começa um passo antes:

1. A plataforma publica uma oferta e fixa a versão e o digest do template. A squad envia uma `IaCStackComposition` com a referência e os parâmetros.
2. No mesmo Controller, o reconciliador da Composition prepara as filhas e verifica suas identidades. Cada `IaCStack` segue o fluxo do diagrama, com suas próprias dependências e regras de aprovação.
3. O pai reúne os resultados. Consulte `status.children` para localizar a filha afetada e `status.nextAction` para saber quem age. O pai não executa um segundo apply.

A Composition é opcional e usa um [CRD alpha separado](https://github.com/iacstack/iac-stack-controller/blob/v0.9.1/charts/iacstack-controller/optional/iacstackcomposition.yaml). [Veja o fluxo no Kind]({{< relref "/docs/getting-started/composition-kind" >}}).

## Separação de responsabilidades

| Componente | Responsabilidade |
| --- | --- |
| API do Kubernetes e `IaCStack` | Guardar a revisão desejada, os inputs JSON, a referência do workflow, a política de ciclo de vida e o status. GitOps pode entregar o manifesto. |
| IaC Stack Controller | Avaliar dependências, suspensão, tentativas e agenda de drift. Coordenar a execução ativa, validar a autorização e registrar o status. |
| Adaptador do motor e contrato de execução | Transportar a intenção e correlacionar fonte resolvida, vínculo, progresso, autorização e resultado com a tentativa correta. |
| Argo Workflows | Orquestrar o WorkflowTemplate selecionado, seus Pods, outputs e etapas de aprovação. |
| Tekton Pipelines | Orquestrar a PipelineRun, as TaskRuns e o CustomRun da aprovação quando necessário. |
| Workflow e runner | Resolver fonte, alvo, identidade e backend. Validar, planejar, aplicar governança, executar e verificar o resultado. |
| Terraform ou OpenTofu e backend | Calcular e aplicar a mudança. Manter o state e usar o lock oferecido pelo backend configurado. |

## Limites de consumo, registro e evidência

Uma pessoa, um controller GitOps, um portal ou uma integração usa a API com permissões próprias. A CLI do operador consulta o Kubernetes. A CLI do runner fornece evidências no workflow. O backend detém state e lock. O preview pode estar no Workflow, em um repositório privado ou em um Secret imutável. Limite os leitores e preserve o plano salvo separadamente.

A plataforma fixa o motor, o namespace de execução e a ServiceAccount no [perfil autorizado]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}). Um alias estático tem precedência mesmo se estiver inválido. Autores confiáveis publicam as definições. A admissão restringe quem pode selecionar cada definição e quais imagens, fontes e inputs são permitidos. Um nome visível não concede permissão.

`trigger` identifica a origem, `sequence` a reserva e `attempt` a tentativa técnica. Na v0.8.5, alterar só o intervalo ou retry pode preservar o plano da execução anterior. Alterar um input ou a origem exige nova avaliação. Um pedido sem efeito pode preservar a convergência anterior se houver prova suficiente. Uma escrita incerta impede replay automático. Consulte [drift]({{< relref "/docs/tutorials/manual-drift" >}}) e [pedidos individuais]({{< relref "/docs/tutorials/manual-run-request" >}}).

## Seleção do motor

Na v0.8.5, os [papéis do Tekton]({{< relref "/docs/reference/tekton-roles" >}}) identificam evidências no grafo criado pela plataforma. No Argo, o adaptador do motor cria um Workflow a partir de um WorkflowTemplate. No Tekton, verifica a especificação aprovada da Pipeline e observa a PipelineRun e suas TaskRuns. Para revisão humana, uma CustomRun aguarda a mesma `IaCStackApproval` tratada pelo controller. A espera dispensa pod de runner. Um auxiliar de armazenamento pode permanecer ativo. Instalações só com Tekton dispensam Argo. O perfil misto precisa dos CRDs e das permissões dos dois motores.

No modo contínuo, a stack pode monitorar drift por intervalo ou Cron. A janela vale apenas para o início da remediação periódica e seus retries. Integrações compatíveis continuam a detecção. Alterações declarativas, pedidos explícitos, OnDemand e Destroy mantêm a própria governança. Uma checagem de dependência pode diagnosticar diferenças sem iniciar Apply.

[Checagens e retentativas]({{< relref "/docs/reference/qualification-v060" >}}) · [Pedidos e evidências]({{< relref "/docs/reference/iacstack-api" >}})

## Adoção de infraestrutura existente

Identifique quem escreve nos recursos e na chave de backend. Registre a linhagem, verifique o plano sem aplicar e interrompa o escritor anterior antes de permitir uma mutação. Preserve o state e confira o resultado real. Portais e automações usam a mesma API com permissões próprias.

## Da declaração ao apply com Argo

1. O controller recebe uma mudança, um pedido de reconciliação ou um horário de drift. Ele resolve o nome do WorkflowTemplate pelo perfil autorizado ou alias.
2. O adaptador do motor entrega a intenção ao Argo. O workflow informa qual revisão Git realmente usou e qual destino e state vai operar.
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

GitOps, drift periódico e pedidos individuais são gatilhos distintos. A política e a aprovação humana precedem a autorização técnica quando exigidas. O modo `ReadOnly` exige uma integração separada e não inicia apply se o check falhar. Alterar a agenda não transfere uma aprovação para outra tentativa.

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

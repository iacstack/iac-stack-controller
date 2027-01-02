---
title: Componentes
weight: 21
---

Imagine que um time pede uma página com duas réplicas do NGINX. Quem faz o quê?

## O que você solicita

- **IaCStack** · Um objeto do Kubernetes com a configuração desejada. Em `spec`, você indica a revisão do código, as entradas e o workflow. O Controller registra o resultado em `status`. Pode representar uma capacidade (*capability*), como criar um servidor com Terraform, configurá-lo com Ansible ou verificar a aplicação com um script.
- **IaCStackComposition** · A oferta pode reunir essas capacidades em um Golden Path reutilizável. A Composition é o pedido concreto da equipe. O Controller cria uma Stack filha por parte da oferta, como Echo e NGINX. Cada filha tem plano, decisão e resultado próprios.

## Quem executa

Um agente GitOps pode sincronizar o YAML revisado com o Kubernetes. Você também pode enviar o arquivo com `kubectl`. O merge por si só não sincroniza o cluster nem aprova o plano.

O **Controller** observa a Stack, verifica as dependências e solicita a execução a um motor autorizado. A plataforma registra uma definição reutilizável. Cada tentativa tem seu próprio objeto de execução.

| Motor | Definição | Execução |
| --- | --- | --- |
| Argo Workflows | WorkflowTemplate | Workflow |
| Tekton Pipelines | Pipeline | PipelineRun |

O **runner** é o ambiente onde rodam ferramentas como o Terraform. O **contrato de execução** entrega ao workflow a intenção efetiva e a identidade da tentativa. O workflow devolve evidências e um resultado estruturado. O Controller confere as evidências e grava o status da Stack.

## Acompanhe o exemplo do NGINX

1. O runner compara o número de réplicas pedido com o ambiente. O Terraform registra os recursos gerenciados no **estado**, guardado em um backend como um volume de laboratório ou S3. O status da Stack não substitui esse arquivo.
2. Com **aprovação** manual, revise o plano da tentativa e aprove pelo Plan ID. O runner ainda precisa de autorização técnica para aplicar. Confira se as duas réplicas ficaram prontas.
3. Um parâmetro da oferta pode definir uma entrada tipada, como o texto da página. `dependsOn` define a ordem. Para transferir um valor, o NGINX publica uma saída pública e uma consumidora a seleciona com `inputRefs`. Os contratos de saída V2 ajudam a identificar quais consumidoras uma mudança pode afetar.

Acrescentar uma verificação com OPA cria uma etapa dentro de um workflow. Uma Composition coordena Stacks distintas.

[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) · [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}) · [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}})

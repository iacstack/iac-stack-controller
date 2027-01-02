---
title: Componentes
weight: 21
---

Imagine que sua equipe precisa de um ambiente web. Como sair de um pedido até uma página do NGINX respondendo pelo balanceador?

## Quatro Stacks para um ambiente web

Uma **IaCStack** é um objeto do Kubernetes que pode representar uma capacidade (*capability*). Em `spec`, `sourceRef` aponta para o código e sua revisão, `workflowRef.name` seleciona como executá-lo e `inputs` fornece valores tipados. Veja cada Stack separadamente. Os nomes de workflows abaixo são exemplos definidos pela plataforma.

1. **Rede.** O workflow `terraform` executa um módulo que recebe a faixa de endereços e cria uma VPC e suas sub-redes. A Stack publica o identificador da rede (`vpc_id`) e a lista de sub-redes (`subnet_ids`).
2. **Infraestrutura web.** O mesmo workflow `terraform` executa outro módulo. Com os dados da rede, ele cria uma instância EC2 e um balanceador. O módulo registra a própria instância no grupo de destinos do balanceador. A Stack publica o alvo do Ansible (`server_target`) e a URL do balanceador (`endpoint`).
3. **Configuração.** O workflow `ansible` recebe `server_target` e o texto da página. Seu playbook instala, configura e inicia o NGINX na EC2.
4. **Verificação.** O workflow `http-check` executa um script que consulta `endpoint`. Ele tenta por um tempo limitado até receber HTTP 200 e o texto esperado. Se o prazo terminar sem os dois, a etapa falha. O resultado volta pelo contrato de execução, sem exigir outra saída pública.

## Um pedido com um Golden Path

A plataforma reúne as quatro definições em uma oferta do catálogo. Esse **Golden Path** define as peças, a ordem, como os dados circulam e o que a equipe informa. A equipe envia uma **IaCStackComposition**, o pedido concreto dessa oferta. O Controller cria quatro Stacks filhas a partir das definições, cada uma com sua própria execução. Ele não importa instâncias existentes.

- **Parâmetros.** A equipe informa “Olá” uma vez. A oferta mapeia esse texto para o conteúdo da página na configuração e para a resposta esperada na verificação.
- **Ordem.** Com `dependsOn`, a infraestrutura espera a rede e a configuração espera a infraestrutura. A verificação depende diretamente da configuração e da infraestrutura.
- **Dados.** Com `inputRefs`, a infraestrutura lê as saídas públicas da rede. A configuração recebe o alvo e a verificação recebe a URL, ambos publicados pela infraestrutura. Assim, o script espera o NGINX ficar pronto e testa o endereço do balanceador.

## O que você pode reutilizar?

- Em outro Golden Path, mantenha o módulo de EC2 e o workflow Terraform e troque o playbook para configurar outro tipo de servidor.
- Aponte o playbook do NGINX para outro servidor compatível.
- Mude a URL e o texto esperado para usar o mesmo script em outro ambiente.

Cada ambiente mantém suas próprias instâncias e seu estado.

## Quem executa

Um agente GitOps pode sincronizar o YAML revisado com o Kubernetes. Você também pode enviar o arquivo com `kubectl`. O merge por si só não sincroniza o cluster nem aprova o plano.

O **Controller** observa a Stack, verifica as dependências e solicita a execução a um motor autorizado. A plataforma registra uma definição reutilizável. Cada tentativa tem seu próprio objeto de execução.

| Motor | Definição | Execução |
| --- | --- | --- |
| Argo Workflows | WorkflowTemplate | Workflow |
| Tekton Pipelines | Pipeline | PipelineRun |

O **runner** é o ambiente onde rodam ferramentas como o Terraform. O **contrato de execução** entrega ao workflow a intenção efetiva e a identidade da tentativa. O workflow devolve evidências e um resultado estruturado. O Controller confere as evidências e grava o status da Stack.

O Terraform registra os recursos que gerencia no **estado**, guardado em um backend como o S3. Se houver **aprovação** manual, revise o plano da tentativa e aprove pelo Plan ID. O runner ainda precisa de autorização técnica para aplicar.

O OPA pode avaliar um plano dentro de um workflow. A Composition coordena as Stacks. Os contratos de saída V2 ajudam a identificar quem pode ser afetado por uma mudança de saída.

Para praticar no Kind, use o exemplo menor com Echo e NGINX e a verificação HTTP opcional.

[Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) · [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}) · [Output Contracts V2]({{< relref "/docs/platform-090/impact" >}})

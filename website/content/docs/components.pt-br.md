---
title: Componentes
weight: 21
---

## O papel de cada componente {#quem-executa}

- **IaCStack** declara uma capacidade no Kubernetes. Em `spec`, `sourceRef` aponta para o código e sua revisão, `workflowRef.name` seleciona o workflow autorizado e `inputs` fornece valores tipados.
- **IaCStackComposition** é o pedido de uma oferta do catálogo. Cada parte da oferta corresponde a uma Stack filha, com sua própria execução.
- **Controller** observa os pedidos, cria as filhas, confere dependências e coordena as tentativas. Ele verifica as evidências e grava o resultado em `status`.
- **Motor de execução** coordena as etapas. No Argo Workflows, um `WorkflowTemplate` define as etapas e um `Workflow` representa uma execução. No Tekton Pipelines, os equivalentes são `Pipeline` e `PipelineRun`.
- **Runner** é o ambiente em que as ferramentas executam o código, como um módulo Terraform, um playbook Ansible ou um script.
- **Contrato de execução** define como o workflow recebe a intenção e a identidade da tentativa e como devolve evidências e um resultado estruturado ao Controller.
- **Estado e backend** trabalham juntos. O Terraform registra no estado os recursos que gerencia. O backend guarda esse estado, por exemplo em um volume ou no S3.

## Exemplo de uso dos componentes {#quatro-stacks-para-um-ambiente-web}

Uma equipe quer servir uma página do NGINX por um balanceador. Veja as quatro Stacks desse ambiente. Os nomes dos workflows são ilustrativos.

1. **Rede.** O workflow `terraform` executa um módulo que recebe uma faixa de endereços em `inputs`, cria a VPC e as sub-redes e publica `vpc_id` e `subnet_ids`.
2. **Infraestrutura web.** A Stack mantém `workflowRef.name: terraform` e muda o `sourceRef` para outro módulo. Com os dados da rede, esse módulo cria uma EC2 e um balanceador e registra a EC2 no grupo de destinos. A Stack publica o alvo do Ansible (`server_target`) e a URL do balanceador (`endpoint`).
3. **Configuração.** O workflow `ansible` recebe o alvo e o texto da página. O playbook instala, configura e inicia o NGINX na EC2.
4. **Verificação.** O workflow `http-check` executa um script que consulta a URL até receber HTTP 200 com o texto esperado. Se o prazo acabar, a verificação falha. O script fornece evidência da execução, sem precisar publicar outra saída.

### Uma tentativa da Stack de infraestrutura

Um agente GitOps pode entregar o manifesto ao Kubernetes após o merge. Quando a rede está pronta, o Controller solicita uma execução ao motor. O Argo cria um `Workflow` ou o Tekton cria um `PipelineRun`. O runner lê o estado no backend e gera o plano da EC2 e do balanceador.

O workflow pode avaliar o plano com OPA. Com aprovação manual, o revisor confere o plano e aprova pelo Plan ID da tentativa. O runner ainda precisa de autorização técnica para aplicar. Após a verificação, o Controller valida o resultado do contrato e registra no `status` da Stack as evidências e as saídas públicas.

## Um pedido com um Golden Path

A plataforma reúne as quatro capacidades em uma oferta reutilizável do catálogo, o **Golden Path**. A equipe envia uma **IaCStackComposition** e o Controller cria as quatro filhas a partir da oferta.

- **Parâmetros.** A equipe informa “Olá” uma vez. A oferta usa esse valor como texto da página e resposta esperada.
- **Ordem.** Com `dependsOn`, a infraestrutura espera a rede e a configuração espera a infraestrutura. A verificação depende diretamente da configuração e da infraestrutura.
- **Dados.** Com `inputRefs`, a infraestrutura lê os IDs da rede. A configuração recebe `server_target` e a verificação recebe `endpoint`, ambos da infraestrutura. Assim, o script espera a configuração do NGINX e testa a URL do balanceador.

Os [contratos de saída V2]({{< relref "/docs/platform-090/impact" >}}) ajudam a identificar quais consumidoras uma mudança pode afetar. Para praticar em escala menor, comece pelo [Quickstart Kind · Terraform]({{< relref "/docs/getting-started/quickstart" >}}) ou acompanhe a verificação HTTP opcional no [Quickstart Kind · Composition]({{< relref "/docs/getting-started/composition-kind#inputrefs" >}}).

## O que você pode reutilizar?

- Em outro Golden Path, mantenha o módulo de EC2 e o workflow Terraform e troque o playbook para configurar outro tipo de servidor.
- Aponte o playbook do NGINX para outro servidor compatível.
- Mude a URL e o texto esperado para usar o mesmo script em outro ambiente.

Cada ambiente mantém suas próprias instâncias e seu estado.

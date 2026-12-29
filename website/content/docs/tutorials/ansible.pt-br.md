---
title: Execute um playbook Ansible existente
description: Use um playbook e seu inventário num workflow do IaC Stack sem reescrevê-los.
weight: 62
---

[Experimente primeiro o Kind + Ansible]({{< relref "/docs/getting-started/ansible-kind" >}}) com Argo ou Tekton. O roteiro abaixo trata de um projeto existente.

O controller não executa Ansible. Use um WorkflowTemplate do Argo com um runner que traga o Ansible e as coleções do playbook. Registre o template como alias e selecione-o com `spec.workflowRef.name` na stack.

1. **Escolha um alvo de teste que você administra.** Mantenha playbook e inventário no Git. O workflow resolve uma revisão revisada e um alvo explícito a partir dos inputs da stack. Não aceite inventários ou credenciais arbitrários nesses inputs.
2. **Dê uma identidade própria ao runner.** Um playbook Kubernetes recebe só as permissões da ServiceAccount para o namespace alvo. Num playbook remoto, a identidade precisa das permissões do transporte e dos alvos configurados, separadas do controller.
3. **Execute e verifique.** No WorkflowTemplate, rode o playbook e confirme o resultado esperado, como uma resposta HTTP do Nginx. Rode de novo para testar idempotência. O modo de checagem do Ansible não equivale a um plan do Terraform nem prova que não haverá mudanças.
4. **Reporte o resultado.** Deixe claras a aprovação e a verificação. Devolva o resultado pelo contrato do IaC Stack; só o código de saída do Ansible não basta. Não reporte sucesso se a verificação falhar.

Você pode separar provisionamento e configuração em stacks diferentes, ordenadas por dependência. Entregue o alvo exato por uma saída ou inventário confiável. Não deixe dois workflows escreverem no mesmo state.

## Inputs tipados no laboratório local

Na v0.8.5, a projeção em `labs/ansible-kind` confere a origem e a revisão `LAB_REVISION` e grava um JSON privado para `ansible-playbook --extra-vars @arquivo`. Só admite `lab_heading` (até 40 caracteres ASCII, começando por letra ou número, com espaços e hífens permitidos) e `lab_show_title` (booleano, padrão `true`). Assim, `"007"` continua texto e `false` continua booleano. O workflow define inventário, conexão e credenciais. A validação local desses valores não comprova a execução no cluster.

## Arquiteturas de referência {#reference-architectures}

| Objetivo | Como o fluxo funciona |
| --- | --- |
| Provisionar uma EC2 com Nginx | Terraform ou OpenTofu cria a instância. O workflow de configuração obtém o ID exato de uma saída confiável, espera o Systems Manager (SSM), aplica o playbook de Nginx e verifica a saúde via HTTP. Separe provisionamento de configuração; a dependência entre stacks ordena o fluxo, mas não substitui a passagem do alvo. |
| Instalar ou manter um agente | Um playbook garante que um agente de monitoramento aprovado esteja na versão desejada, configurado e ativo. Rode depois do provisionamento, sob demanda ou periodicamente para corrigir drift. Confira a saúde do serviço e garanta que repetir seja seguro. |
| Aplicar uma configuração de hardening | Compare as máquinas autorizadas com um baseline versionado do sistema. Aplique mudanças aprovadas em um lote pequeno, na janela de manutenção, com revisão quando exigida. Depois, confirme que a máquina continua passando nas verificações operacionais. |
| Ligar e desligar homologação | Use uma agenda para rodar AWS CLI e Bash apenas nas instâncias autorizadas. Veja o [guia de scripts de Day 2]({{< relref "/docs/tutorials/day2-scripts" >}}). Use Ansible para configurar o sistema após a partida, não como requisito para ligar ou desligar. |

## Configurar uma instância após a partida {#ec2-eventbridge-ssm}

**EC2 em `running` → EventBridge → integração → pedido de reconciliação no Kubernetes → workflow no Argo → Ansible via SSM → verificação e resultado.**

1. **Filtre e confira se a instância está no escopo.** O [EventBridge recebe a mudança de estado da EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/monitoring-instance-state-changes.html). Filtre por `running`. A integração consulta a instância e confere conta, região, tags de inclusão e o mapeamento para um alvo conhecido. Não deixe o payload do evento escolher playbook, role, namespace ou host arbitrário.
2. **Peça reconciliação.** Se a instância estiver cadastrada, envie o pedido para a stack mapeada usando o `IaCStackReconcileRequest` existente, com o mesmo nome e namespace da stack. Dê à integração só `get` e `patch` nesse recurso. Descarte eventos duplicados, reutilize a mesma sequência em novas tentativas de entrega e serialize as atualizações. A integração não aprova nem roda o playbook. [Permissões e sequência do pedido](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md#permit-an-operator-to-request-a-check).
3. **Cheque o acesso antes de aplicar.** `running` não significa que o SSM já está disponível. O workflow confere de novo o alvo e a inclusão no fluxo, espera por um tempo limitado até a instância gerenciada ficar acessível e usa a identidade separada do runner, com permissões restritas ao alvo, à sessão e aos artefatos necessários. Se as checagens falharem, não aplique.
4. **Configure e valide.** Respeite a aprovação, quando configurada. Rode o playbook idempotente na instância exata e verifique se o agente ou serviço ficou saudável ou se o baseline foi aplicado. Só reporte sucesso após verificar. Uma reconciliação periódica pode corrigir drift mesmo sem outra mudança no estado da EC2.

A integração externa transforma o evento em pedido; o IaC Stack não assina eventos do EventBridge nativamente. O workflow é dono do playbook, das permissões e da aprovação. Veja o [lab local de Ansible]({{< relref "/docs/labs" >}}) para experimentar um exemplo menor do mesmo padrão.

**Próximo passo:** [Registre seu workflow e mapeie as saídas]({{< relref "/docs/tutorials/create-workflow" >}}).

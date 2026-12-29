---
title: Integre scripts de shell ou uma CLI
description: Transforme um script operacional em um workflow repetível e fácil de diagnosticar.
weight: 64
---

Mantenha o script no Git ou no runner. O IaC Stack coordena o pedido. Seu workflow executa o comando, verifica o efeito e publica o resultado. Uma tarefa de shell pode funcionar sem state do Terraform.

1. **Comece com leitura.** No sandbox, faça um inventário com AWS CLI ou uma consulta Kubernetes e gere um relatório sem dados sensíveis. Use uma ServiceAccount dedicada e limite o acesso à conta, ao namespace e aos recursos do teste.
2. **Deixe a alteração explícita.** Se adicionar uma ação como ligar ou desligar, permita só os alvos definidos, leia o estado antes de mudar e trate repetições como operação segura. Aplique as aprovações adequadas e verifique o resultado. Não registre credenciais nem publique URLs assinadas no status da stack.
3. **Use um workflow registrado.** Ligue inputs e resultados ao contrato. Um pedido sob demanda ou uma checagem cron dispara reconciliação, mas não autoriza mudanças. O workflow continua responsável pela política e pelo resultado. Garanta que a etapa de reconciliação faz o que você espera: o gatilho não executa o script por conta própria.

## Escolha o gatilho

Para uma checagem periódica em uma stack `Continuous`, use [intervalo ou cron]({{< relref "/docs/tutorials/reconciliation-triggers" >}}). Para uma tarefa pontual em uma stack `OnDemand`, envie uma [RunRequest]({{< relref "/docs/reference/run-requests" >}}). Um agendador externo pode enviar um pedido por operação. O workflow define como ligar, desligar e verificar o resultado.

## Inventário com a CLI da nuvem {#cloud-cli}

Monte um [runner próprio]({{< relref "/docs/tutorials/custom-runner" >}}) com Bash e a AWS CLI ou a Azure CLI. Use uma identidade de leitura restrita à conta de teste ou ao grupo de recursos. Liste as máquinas selecionadas, confira o escopo do pedido e informe a contagem. Mantenha o inventário detalhado privado. Sua plataforma fornece a CLI, as credenciais e o workflow.

## Ajuste as réplicas de um Deployment de teste {#scale}

Para um Deployment gerenciado por esse workflow, mantenha a quantidade diurna de réplicas em configuração versionada. Permita apenas namespaces e nomes aprovados. Use um agendador externo para pedir a redução após o expediente e a restauração pela manhã. Confira a contagem observada e a prontidão das réplicas após restaurar. Coordene o ajuste com autoscalers e GitOps para que apenas um sistema controle as réplicas.

São padrões de integração, não evidência de qualificação de ações por AWS SSM ou CLI nesta release.

Para encadear o start com configuração via SSM, veja [o exemplo de EC2 com EventBridge e Ansible]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

**Próximo passo:** [Agende ou solicite reconciliação no Kubernetes]({{< relref "/docs/tutorials/reconciliation-triggers" >}}).

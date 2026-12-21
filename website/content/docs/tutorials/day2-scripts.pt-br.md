---
title: Traga uma rotina Shell ou CLI
description: Transforme um script operacional em um workflow repetível e fácil de diagnosticar.
weight: 64
---

Mantenha a rotina no seu runner ou no Git. O IaC Stack decide quando reconciliar; o workflow do Argo decide como executar e verificar a operação. O script não precisa usar Terraform nem manter um state do Terraform.

1. **Comece com leitura.** No sandbox, faça um inventário com AWS CLI ou uma consulta Kubernetes e gere um relatório sem dados sensíveis. Use uma ServiceAccount dedicada e limite o acesso à conta, ao namespace e aos recursos do teste.
2. **Deixe a alteração explícita.** Se adicionar uma ação como ligar ou desligar, permita só os alvos definidos, leia o estado antes de mudar e trate repetições como operação segura. Aplique as aprovações adequadas e verifique o resultado. Não registre credenciais nem publique URLs assinadas no status da stack.
3. **Use um workflow registrado.** Ligue inputs e resultados ao contrato. Um pedido sob demanda ou uma checagem cron dispara reconciliação, mas não autoriza mudanças. O workflow continua responsável pela política e pelo resultado. Garanta que a etapa de reconciliação faz o que você espera: o gatilho não executa o script por conta própria.

São padrões de integração, não evidência de qualificação de ações por AWS SSM ou CLI nesta release.

Para encadear o start com configuração via SSM, veja [o exemplo de EC2 com EventBridge e Ansible]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

**Próximo passo:** [Teste uma checagem agendada e sob demanda no Kind]({{< relref "/docs/kind-labs/reconciliation-triggers" >}}).

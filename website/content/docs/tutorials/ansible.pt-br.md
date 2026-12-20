---
title: Execute um playbook Ansible existente
description: Use um playbook e seu inventário num workflow do IaC Stack sem reescrevê-los.
weight: 62
---

O controller não executa Ansible. Use um WorkflowTemplate do Argo com um runner que traga o Ansible e as coleções do playbook. Registre o template como alias e selecione-o com `spec.workflowRef.name` na stack.

1. **Escolha um alvo de teste que você administra.** Mantenha playbook e inventário no Git. O workflow resolve uma revisão revisada e um alvo explícito a partir dos inputs da stack. Não aceite inventários ou credenciais arbitrários nesses inputs.
2. **Dê uma identidade própria ao runner.** Um playbook Kubernetes recebe só as permissões da ServiceAccount para o namespace alvo. Num playbook remoto, a identidade precisa das permissões do transporte e dos alvos configurados, separadas do controller.
3. **Execute e verifique.** No WorkflowTemplate, rode o playbook e confirme o resultado esperado, como uma resposta HTTP do Nginx. Rode de novo para testar idempotência. O modo de checagem do Ansible não equivale a um plan do Terraform nem prova que não haverá mudanças.
4. **Reporte o resultado.** Deixe claras a aprovação e a verificação. Devolva o resultado pelo contrato do IaC Stack; só o código de saída do Ansible não basta. Não reporte sucesso se a verificação falhar.

Você pode separar provisionamento e configuração em stacks diferentes, ordenadas por dependência. Entregue o alvo exato por uma saída ou inventário confiável. Não deixe dois workflows escreverem no mesmo state.

**Próximo passo:** [Registre seu workflow e mapeie as saídas]({{< relref "/docs/tutorials/create-workflow" >}}).

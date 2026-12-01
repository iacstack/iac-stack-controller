---
title: Como funciona
description: Acompanhe a intenção da stack da API do Kubernetes até o Argo Workflows.
weight: 30
---

1. **Declare a intenção.** Uma `IaCStack` especifica fonte, revisão, inputs e um alias de workflow. Os inputs podem corresponder diretamente a variáveis IaC ou descrever uma intenção que o workflow traduz.
2. **Coordene a execução.** O controller avalia as dependências e as regras de agendamento da stack e envia a intenção à integração registrada do Argo Workflows.
3. **Execute o workflow.** O workflow resolve a fonte e o vínculo com o alvo, planeja a mudança, aplica suas regras de governança e reporta o resultado. Quando a autorização está habilitada, o workflow confirma o grant para a intenção vigente antes do apply.
4. **Reconcilie ao longo do tempo.** O controller registra o resultado e agenda novas checagens. Um workflow compatível detecta drift e pode corrigi-lo automaticamente ou aguardar aprovação. A stack pode solicitar destruição explícita ou definir uma política de retenção ou destruição dos recursos na exclusão.

## Acompanhe a execução

GitOps ou kubectl podem criar a stack. O alias escolhe qual template processa a intenção. Consulte `status.execution` na stack e abra o Workflow correspondente para inspecionar plan, política, aprovação e resultado.

[Diagrama completo e separação de responsabilidades]({{< relref "/docs/architecture" >}}) · [Tutoriais de workflows]({{< relref "/docs/tutorials" >}})

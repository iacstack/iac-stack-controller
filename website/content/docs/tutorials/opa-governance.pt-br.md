---
title: Governança com OPA
weight: 30
---

1. Registre `opa-governed` e execute validate, plan e a avaliação de política.
2. Teste uma mudança para cada decisão. `AutoApply` segue para autorização e apply, `ManualApproval` pausa para revisão e `Reject` bloqueia a tentativa.
3. Altere um ConfigMap gerenciado fora da stack. Observe uma checagem agendada de drift com uma política que permite correção automática. Repita com uma política que exige aprovação e confira a correção após aprovar.

[Diagrama do workflow com OPA](https://github.com/iacstack/iac-stack-controller/blob/main/docs/diagrams/execute-selected-workflow.svg)

O workflow publica a fonte resolvida e o vínculo com o alvo antes de solicitar autorização. Para uma tentativa elegível, o controller concede autorização e o workflow confirma o grant antes de aplicar. O controller registra o resultado e a decisão de política fica no workflow.

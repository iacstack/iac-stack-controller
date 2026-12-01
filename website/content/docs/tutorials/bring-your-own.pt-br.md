---
title: Traga seu próprio workflow
weight: 60
---

Reaproveite módulos, backend, runner e governança de uma pipeline existente, inclusive uma que hoje roda no GitHub Actions. Adapte a lógica de execução para um WorkflowTemplate no Argo e conecte-o pelo contrato da IaCStack.

1. Identifique os passos de resolução de fonte e alvo, plan, revisão e apply.
2. Empacote as dependências do runner e a CLI `iacstack` versionada. Você também pode implementar o transporte descrito no contrato de execução.
3. Dê ao workflow uma ServiceAccount para o alvo e o state. Registre o alias, o template e a configuração do contrato no controller. Selecione o alias com `spec.workflowRef.name`.
4. Confira identidade do alvo, vínculo com o backend, locking e propriedade do state. Desabilite escritas pela pipeline anterior durante a transição.
5. Rode o primeiro plan em um ambiente controlado. Se a configuração for idêntica, a adoção deve reportar `NoChanges` e preservar a identidade do recurso. Teste uma mudança controlada de input antes do uso regular.

![Pipeline existente antes e depois da adoção]({{< site-asset "diagrams/seamless-adoption.svg" >}})

[Contrato de execução e CLI]({{< relref "/docs/reference/execution-contract" >}}) · [Operação]({{< relref "/docs/operations" >}})

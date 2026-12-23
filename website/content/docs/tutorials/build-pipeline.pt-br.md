---
title: Construa uma pipeline do zero
description: Monte e execute um WorkflowTemplate multi-step.
weight: 80
---

Comece pelo quickstart funcional. O [WorkflowTemplate e RBAC]({{< site-asset "examples/consumer/workflow.yaml" >}}) implementa os steps abaixo. Os trechos explicam cada parte e não são manifests independentes.

## 1. Declare entrypoint e identidade

```yaml
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: iacstack-governed-lab
  namespace: argo-workflows
spec:
  entrypoint: pipeline
  serviceAccountName: iacstack-quickstart
  arguments:
    parameters:
      - name: intent
```

O controller preenche intent. Configure as permissões Kubernetes de task results do runner; autorização acrescenta get na IaCStack e patch no status para o claim. Configure acesso ao alvo/backend separadamente pela identidade do provedor apropriado. Veja [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}). Lab restringe a três stacks nomeadas; produção também exige admissão restrita ao claim.

## 2. Desenhe etapas
| Step | Responsabilidade | Contrato |
| --- | --- | --- |
| plan | Validar intenção, resolver Git e binding, init, validate, salvar plano | resolve e token |
| policy | OPA avalia documento derivado do plan | Resultado Argo |
| progress | Reportar necessidade de aprovação | execution-progress |
| approval | Suspend opcional, Reject padrão | Output supplied Argo |
| authorize | Decisão, pedido de token ou resultado terminal | authorization-request/result |
| apply | Conferir token, claim, apply do plano salvo, verificar | claim e Verified |

## 3. Escolha imagem por step

Use runner oficial via script.image ou container.image, ou [seu runner próprio]({{< relref "/docs/tutorials/custom-runner" >}}) com CLI. Passe INTENT e WORKFLOW aos steps da CLI. OPA usa imagem separada e política montada. Nomes de etapas e ferramentas são definidos por você.

## 4. Resolva e transporte
Valide repositório/path e binding existente, respeite pinnedReference, resolva commit imutável e publique output da CLI:

```yaml
outputs:
  parameters:
    - name: execution-binding
      globalName: execution-binding
      valueFrom:
        path: /tmp/resolved-source
```

Exemplo salva workspace e plano binário em PVC por workflow. Token vincula hash do plano, revisão, binding, hash de intent e engine. OPA lê documento pequeno de decisão, não state. Consulte [Área de trabalho e artefatos]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## 5. Aprovação não é autorização

```bash
iacstack authorization request --token "$TOKEN"
# Complete request step and publish the global output.
# In a separate apply step, verify saved plan and context:
iacstack authorization claim --token "$TOKEN" --timeout 30s
# Apply the verified saved plan and verify the outcome.
```

Use steps distintos de pedido e mutação. Apply sem mudanças reporta NoChanges; recusa reporta Blocked; falhas falham o step. Verified exige verificação real. Consulte [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}}).

## 6. Registre e teste

Os [values Helm completos]({{< site-asset "examples/consumer/controller-values.yaml" >}}) registram alias e mapeiam sinais. Três manifests de stack exercitam decisões com mesmo workflow. Para aprender a registrar o alias e testar uma intenção, siga [Crie um WorkflowTemplate]({{< relref "/docs/tutorials/create-workflow" >}}). Compare os resultados de política no [laboratório de OPA]({{< relref "/docs/labs" >}}). Produção exige integridade de workspace, proveniência, validação de alvo, locking e admissão mais fortes que o lab educacional.

Próximo passo: [Migre GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}).

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

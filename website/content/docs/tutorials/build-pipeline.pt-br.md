---
title: Construa uma pipeline do zero
description: Monte e execute um WorkflowTemplate multi-step.
keywords: ["OPA", "Open Policy Agent"]
weight: 80
---

Para uma base reutilizável com checkout Git em Argo ou Tekton, siga [Crie seu próprio workflow]({{< relref "/docs/tutorials/create-workflow" >}}). Aqui vamos estudar o perfil avançado `governed-lab`, que usa OpenTofu, política OPA e scripts montados por Kustomize.

O [WorkflowTemplate e RBAC]({{< site-asset "examples/consumer/workflow.yaml" >}}) implementa os steps abaixo. Os trechos explicam cada parte e não são manifests independentes.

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

Com `ControllerClaimV1`, permita `get` em `iacstacks` e `create` em `iacstackclaims` no namespace da stack. A permissão de resultados do Argo fica no namespace de execução. Separe o acesso ao backend e ao alvo. O protocolo anterior `LegacyPatch` usa `patch` em `iacstacks/status`. [RBAC e identidade]({{< relref "/docs/operations/rbac-identity" >}}).

## 2. Desenhe etapas
| Step | Responsabilidade | Contrato |
| --- | --- | --- |
| plan | Validar intenção, resolver Git e binding, init, validate, salvar plano | resolve e token |
| policy | OPA avalia documento derivado do plan | Resultado Argo |
| progress | Reportar necessidade de aprovação | execution-progress |
| approval | Suspend opcional, Reject padrão | Parâmetro fornecido no Argo |
| authorize | Decisão, pedido de token ou resultado terminal | authorization-request/result |
| apply | Conferir token, claim, apply do plano salvo, verificar | claim e Verified |

## 3. Escolha imagem por step

Escolha [sua imagem]({{< relref "/docs/tutorials/custom-runner" >}}) ou um runner de referência em `container.image`. Monte os scripts como arquivos. Passe `INTENT` e `WORKFLOW` para a CLI de execução e `IACSTACK_WORKFLOW_UID` para o claim. A etapa OPA usa uma imagem própria e lê a política montada.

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

O exemplo salva o workspace e plano binário em PVC por workflow. O token vincula o hash do plano, a revisão, o binding, o hash da intenção e a ferramenta. OPA lê documento pequeno de decisão, não state. Consulte [Área de trabalho e artefatos]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## 5. Separe a aprovação da autorização técnica

```bash
iacstack authorization request --token "$TOKEN"
# Publique a saída global e conclua a etapa de solicitação.
# Confira o plano salvo e o contexto na etapa de apply.
iacstack authorization claim --token "$TOKEN" --timeout 30s
# Aplique o plano conferido e verifique o resultado.
```

Use steps distintos de pedido e mutação. Apply sem mudanças reporta NoChanges; recusa reporta Blocked; falhas falham o step. Verified exige verificação real. Consulte [Referência da CLI]({{< relref "/docs/reference/execution-cli" >}}).

## 6. Registre e teste

Os [values Helm completos]({{< site-asset "examples/consumer/controller-values.yaml" >}}) registram alias e mapeiam sinais. Três manifests de stack exercitam decisões com mesmo workflow. Para aprender a registrar o alias e testar uma intenção, siga [Crie um WorkflowTemplate]({{< relref "/docs/tutorials/create-workflow" >}}). Compare os resultados de política no [laboratório de OPA]({{< relref "/docs/labs" >}}). Produção exige integridade de workspace, proveniência, validação de alvo, locking e admissão mais fortes que o lab educacional.

Próximo passo: [Migre GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}).

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

---
title: Personalizar o Argo Workflows
weight: 31
---

Comece com uma execução do laboratório e mantenha seu workflow aberto em outra aba. Há dois lugares para configurar: os values do chart **argo-workflows** controlam a listagem; o **WorkflowTemplate** define os metadados de cada execução, os artefatos e os parâmetros da aprovação. Os exemplos abaixo correspondem aos arquivos em website/static/examples/eks-lab. [Preparar o laboratório EKS]({{< relref "/docs/eks-labs" >}}).

[Referência oficial de WorkflowTemplate](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/) e [variáveis do Argo](https://argo-workflows.readthedocs.io/en/latest/variables/).

## 1. Exiba a stack e filtre a lista

Em argo-values.yaml, adicione uma coluna baseada na label que o controller já publica. No ensaio, quatro colunas quebraram linhas e workflows antigos apareciam com unknown. Uma coluna preservou espaço para o nome do workflow.

```yaml
controller:
  columns:
  - name: Stack
    type: label
    key: iacstack.io/stack-name
```


```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.20 -n argo-workflows --reuse-values -f argo-values.yaml --wait
```

Para filtrar por ambiente, engine e operação, confira ou edite este bloco em spec.workflowMetadata do WorkflowTemplate escolhido em `rendered/workflows/direct.yaml` ou `rendered/workflows/manual.yaml` (direto ou manual). As labels serão gravadas nas novas execuções. Ajuste o ambiente ao perfil do template. O template direto de SG usa SANDBOX. O template manual usa PROD para demonstrar campos de aprovação obrigatórios. O rótulo do exemplo não indica uma conta de produção.

```yaml
spec:
  workflowMetadata:
    labels:
      experience.iacstack.io/environment: PROD
      experience.iacstack.io/engine: Terraform
    labelsFrom:
      experience.iacstack.io/operation:
        expression: "jsonpath(workflow.parameters.intent, '$.intent.operation')"
```


```bash
kubectl apply --dry-run=server -k rendered
kubectl apply -k rendered
# After submitting a new stack attempt:
kubectl -n argo-workflows get workflows -l 'experience.iacstack.io/environment=PROD,experience.iacstack.io/engine=Terraform' --show-labels
```

Na lista do Argo, use o mesmo seletor em Labels. O filtro por iacstack.io/stack-name localiza todas as tentativas de uma stack. Compare o nome com status.execution.workflow antes de tomar uma decisão.

## 2. Publique o plan review e o policy review

Para mudar o relatório, siga a cadeia do exemplo: **placeholders no HTML → renderer da pipeline → artefato de saída → visualizador do Argo**. Por exemplo, `@CREATE@` em `reports/plan-review.html` recebe a contagem calculada pelo `reports/report.jq`, chamado pelo `reports/render-report.sh`. O passo grava `/tmp/plan-review.html`; o Argo envia o arquivo para o repositório de artefatos (S3 no lab) e o Argo Server o disponibiliza na interface. Veja [artefatos no Argo](https://argo-workflows.readthedocs.io/en/latest/walk-through/artifacts/) e [configuração do repositório](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/).

Os relatórios HTML são opcionais. O controller não lê esses arquivos; quem revisa pode usar o log nativo do Plan. No lab EKS, abra `scripts/security-group-manual/plan.sh`. O script calcula o SHA-256 do plano salvo e passa o JSON e os metadados a `reports/render-report.sh`. O Kustomize empacota `reports/` num ConfigMap que o Argo monta em `/review`. O filtro jq seleciona e mascara campos, escapa o texto e preenche `plan-review.html`. Mantenha o plano binário privado.

```bash
MODE=plan
FINGERPRINT=$(sha256sum /workspace/change.plan | cut -d ' ' -f1)
"$IAC_ENGINE" show -json /workspace/change.plan | bash /review/render-report.sh --arg mode "$MODE" --arg stack "$STACK" --arg environment "$ENVIRONMENT" --arg engine "$ENGINE_LABEL" \
  --arg version "$VERSION" --arg operation "$OPERATION" --arg execution "$WORKFLOW_UID" --arg revision "$REVISION" \
  --arg workflow "$WORKFLOW" --arg generated "$(date -u +%FT%TZ)" --arg fingerprint "$FINGERPRINT" \
  --arg policy_revision "${POLICY_REVISION:-}" > /tmp/plan-review.html
```

Em outputs.artifacts do produtor, publique o arquivo sem compressão. A chave inclui o UID para que duas tentativas não compartilhem o relatório. Só o cenário OPA publica um segundo relatório. Em `workflows/opa.yaml`, a decisão do OPA chega como parâmetro a `governance-review`; o gerador usa `mode=policy`. Esse passo vem antes de `manual-approval`.

```yaml
outputs:
  artifacts:
  - name: plan-review
    path: /tmp/plan-review.html
    archive:
      none: {}
    s3:
      key: artifacts/aws-sg/{{workflow.uid}}/plan-review.html
```


```bash
set -euo pipefail
MODE=policy
printf '"%s"' "$DECISION" | bash /review/render-report.sh --arg mode "$MODE" --arg stack "$STACK" --arg environment "$ENVIRONMENT" --arg engine "$ENGINE_LABEL" \
  --arg version "$VERSION" --arg operation "$OPERATION" --arg execution "$WORKFLOW_UID" --arg revision "$REVISION" \
  --arg workflow "$WORKFLOW" --arg generated "$(date -u +%FT%TZ)" --arg fingerprint "$FINGERPRINT" \
  --arg policy_revision "${POLICY_REVISION:-}" > /tmp/policy-review.html
```

O segundo artefato usa o nome policy-review, o arquivo /tmp/policy-review.html e a chave artifacts/opa-aws/{{workflow.uid}}/policy-review.html. Em Argo → nó → Artifacts, abra ambos e compare o fingerprint. Plan review mostra contagens e atributos selecionados; o log do plan contém o diff nativo. Policy review mostra a decisão agregada e a revisão da política. Se aparecer 403, confira a identidade de leitura do Argo Server e os prefixos do reader-permissions.json. Mantenha o HTML estático e teste no iframe autenticado.

## 3. Monte o formulário do gate

[Parâmetros interativos no Argo](https://argo-workflows.readthedocs.io/en/latest/intermediate-inputs/).

O formulário existe no lab manual e no lab OPA. O trecho abaixo vem de `workflows/steps/opa.yaml`. No lab manual, revise apenas o Plan Review e o log completo.

Em spec.templates, localize approval. suspend abre a espera. Cada parâmetro de input cria um campo no formulário Modify parameters. Decision usa enum para oferecer opções; Change-Ticket e Review-Comments aceitam texto. supplied expõe os valores enviados como outputs do mesmo nome. Os controles Resume e OK pertencem à interface do Argo.

```yaml
name: approval
suspend:
  duration: 24h
inputs:
  parameters:
  - name: Decision
    default: Reject
    enum:
    - Reject
    - Approve
    description: Review both reports and the full plan log. Approve requests authorization; Reject blocks apply. The recorded identity depends on the login method.
  - name: Change-Ticket
    default: ''
    description: 'PROD: required. Enter your change ticket identifier, for example CHG0001234. Maximum 64 characters.'
  - name: Review-Comments
    default: ''
    description: 'PROD: required. Explain the review in up to 1000 characters. Do not enter secrets.'
outputs:
  parameters:
  - name: Decision
    valueFrom:
      supplied: {}
      default: Reject
  - name: Change-Ticket
    valueFrom:
      supplied: {}
      default: ''
  - name: Review-Comments
    valueFrom:
      supplied: {}
      default: ''
```

![Formulário real do SG]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 4. Passe a decisão para a pipeline

O trecho abaixo vem de `workflows/opa.yaml`. No lab manual, a pausa depende de o plano ter mudanças, não de uma decisão OPA.

Em pipeline.steps, o passo manual-approval chama esse template. O passo authorize recebe os três outputs em arguments.parameters. A expressão acessa nomes com hífen entre colchetes, usa get para campos opcionais e fornece valores seguros quando o gate foi pulado.

```yaml
name: authorize
templateRef:
  name: iacstack-governed-opa-aws-steps
  template: authorize
arguments:
  parameters:
  - name: approval
    value: '{{=steps.policy.outputs.result == ''RequireApproval'' ? (get(steps[''manual-approval''].outputs.parameters, ''Decision'') ?? ''Reject'') : ''Reject''}}'
  - name: change-ticket
    value: '{{=steps.policy.outputs.result == ''RequireApproval'' ? (get(steps[''manual-approval''].outputs.parameters, ''Change-Ticket'') ?? '''') : ''''}}'
  - name: review-comments
    value: '{{=steps.policy.outputs.result == ''RequireApproval'' ? (get(steps[''manual-approval''].outputs.parameters, ''Review-Comments'') ?? '''') : ''''}}'
```

Trecho do template de destino: declare as entradas e associe-as a variáveis de ambiente do script. No shell, leia os valores entre aspas. O template completo também recebe decision, token, stack e fingerprint.

```yaml
name: authorize
inputs:
  parameters:
  - name: approval
  - name: change-ticket
  - name: review-comments
container:
  env:
  - name: APPROVAL
    value: '{{inputs.parameters.approval}}'
  - name: CHANGE_TICKET
    value: '{{inputs.parameters.change-ticket}}'
  - name: REVIEW_COMMENTS
    value: '{{inputs.parameters.review-comments}}'
```


```bash
jq -n --arg decision "$APPROVAL" --arg ticket "$CHANGE_TICKET" --arg comment "$REVIEW_COMMENTS" \
  '{decision:$decision, changeTicket:$ticket, reviewComments:$comment}'
```

A validação real em authorize ocorre após Resume. Reject gera Blocked/ApprovalRejected. No perfil PROD, Approve sem ticket ou comentário gera Blocked/InvalidApprovalParameters. Os limites são 64 e 1000 caracteres. Depois da validação, a pipeline solicita autorização para o plano; o apply confere o fingerprint e obtém o claim. O registro de auditoria inclui tentativa, ticket e fingerprint. Um comentário ou uma credencial compartilhada não identifica uma pessoa.

**Opcional: valide o chamado no ITSM.** O lab valida presença e comprimento do campo; não consulta um ITSM. Para integrar o seu, passe o output `Change-Ticket` do formulário ao parâmetro `change-ticket` e leia `CHANGE_TICKET` no passo de validação. No caminho de aprovação humana, consulte o ITSM com uma identidade própria do workflow. Confira se o chamado está aprovado e se cobre o ambiente, o alvo e a janela da mudança. Se estiver inválido, ou se a consulta falhar, bloqueie a execução; não solicite autorização nem execute o apply. Não use um ticket vazio no caminho automático: defina explicitamente se a política da sua organização permite pular essa checagem.

A aprovação **humana** no Argo registra a decisão do revisor. A **autorização do controller** é o controle de execução do plano: após as checagens, a pipeline solicita autorização e faz o claim antes de aplicar. Um `Approve` no formulário, sozinho, não autoriza o apply.

**Para acrescentar outro campo**, por exemplo Cost-Center, adicione input e output supplied no gate, encaminhe o output em arguments.parameters, declare a entrada em authorize e associe-a a COST_CENTER. Defina ali a regra de validação e inclua o valor no JSON de auditoria se necessário. Teste uma nova tentativa com valor, outra sem valor e uma execução automática que pula o gate.

- [Integre IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): aprenda Plan → Gate → apply, revisão ou bloqueio; [reforce seu workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) em um guia separado.

---
title: Revise e aprove pelo terminal
description: Encontre a execução ativa, leia a evidência salva e envie a aprovação pelo Kubernetes.
weight: 7
draft: true
---

**Prévia de desenvolvimento.** Instale controller, runner e CRDs da mesma revisão, conforme o [lab componível]({{< relref "/docs/labs/composable" >}}). A aprovação nativa é o padrão. Para habilitar a aprovação pelo terminal, edite o `manual/workflow.yaml`:

1. Em `spec.arguments.parameters`, troque `approval-mode` para `managed`. Ajuste `approval-ttl` se quiser um prazo menor no lab.
2. Em `plan.container.env`, troque `PUBLISH_REVIEW` para `"true"`. Em `plan.outputs.artifacts`, declare `{name: plan-review-text, path: /tmp/plan.txt, archive: {none: {}}}`.
3. Para exigir CHG, ajuste `require-chg` para `"true"` e adicione `chg` aos inputs e outputs do `approval`, seguindo o [exemplo do contrato no GitHub](https://github.com/iacstack/iac-stack-controller/blob/742b47fdb6d914fa2630e3092144d3b10f3e592d/docs/managed-approval.md#try-it). Omitir CHG é o padrão.
4. Configure um repositório privado de artefatos do Argo, retenha a evidência além do prazo de aprovação e reaplique o lab com `kubectl apply -k examples/composable-pipeline`. O backend S3 de state é independente desse repositório.

## 1. Encontre a execução pendente

Leia a aprovação pendente de uma única captura do status da stack. O UID do Workflow, o ID do nó, o ID do plano e o prazo identificam a decisão exata. O status `Waiting`, sozinho, não indica que existe aprovação humana pendente. Para ver logs das etapas, consulte [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

O primeiro comando lista as stacks do namespace. Depois, salve a resposta da stack escolhida uma vez só: o ID extraído e a rota do artefato vão vir da mesma captura.

```bash
NS=platform-system
STACK=compose-manual
kubectl -n "$NS" get iacstacks
```

```bash
SNAPSHOT="$(kubectl -n "$NS" get iacstack "$STACK" -o json)"
```

Confira se `pending` está ativo e veja o prazo. Guarde o ID para usar só depois de revisar o arquivo na etapa 2.

```bash
jq '.status.execution.approval | {pending, planID, expiresAt, required}' <<< "$SNAPSHOT"
REVIEWED_ID="$(jq -er '.status.execution.approval.planID' <<< "$SNAPSHOT")"
```

## 2. Leia a evidência daquele plano

Use a mesma captura para obter a rota do artefato. Defina `IACSTACK_ARGO_URL` com a URL HTTPS confiável do Argo Server e `IACSTACK_ARGO_TOKEN` com um token temporário da sua identidade Kubernetes de leitura. O Argo Server usa autenticação no modo cliente e tem seu próprio acesso ao armazenamento. Você não precisa de credencial do S3.

```bash
ARTIFACT_PATH="$(iacstack approval plan-path <<< "$SNAPSHOT")" &&
  printf 'Authorization: Bearer %s\n' "$IACSTACK_ARGO_TOKEN" |
    curl -fsS --proto '=https' -H @- "${IACSTACK_ARGO_URL%/}$ARTIFACT_PATH"
```

Isso lê o arquivo de revisão mesmo depois que o Pod do Plan é removido, enquanto o Argo ainda localizar a execução e o artefato. Não recupera o log completo das outras etapas. Para uma consulta rápida, o plugin opcional `kubectl iacstack plan "$STACK" -n "$NS"` busca o pedido atual. Para tomar uma decisão, use a captura acima para associar a evidência ao ID correto.

Para investigar outros passos, use `kubectl iacstack steps "$STACK" -n "$NS"`, `kubectl iacstack logs "$STACK" -n "$NS" --step team-check` ou `kubectl iacstack artifacts "$STACK" -n "$NS" --step team-check`. Os nomes do step e do artefato vêm do workflow.

## 3. Decida e acompanhe o resultado

Instale o plugin de exemplo `kubectl-iacstack` e o binário `iacstack` da mesma revisão no PATH. Envie o ID da captura que você realmente revisou. Se o workflow não exigir CHG, omita `--field`.

```bash
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$REVIEWED_ID" --field chg=CHG00042
kubectl -n "$NS" get iacstack "$STACK" -w
```

Para rejeitar em vez de aprovar:

```bash
kubectl iacstack reject "$STACK" -n "$NS" --plan-id "$REVIEWED_ID"
```

Só identidades com permissão para criar `iacstackapprovals.iacstack.io` no namespace da stack podem enviar decisões. Leitura da stack e do Workflow é uma permissão separada. O aprovador não precisa editar Workflows. O controller valida e encaminha a decisão ao gate certo; o Argo executa o Apply com o plano salvo. Rejeição, decisão fora do prazo ou plano substituído não liberam o Apply. Enviar a decisão não confirma a aplicação: acompanhe a stack e confira as condições finais.

A aprovação gerenciada aceita um gate por execução e não oferece suporte ao status de nós compactado ou armazenado fora do Workflow. A pipeline decide se precisa de gate. Dar Resume no Argo não substitui uma decisão aceita para um gate gerenciado. Para os outputs do Workflow, RBAC e o contrato completo, veja o [guia de aprovação no GitHub](https://github.com/iacstack/iac-stack-controller/blob/742b47fdb6d914fa2630e3092144d3b10f3e592d/docs/managed-approval.md).

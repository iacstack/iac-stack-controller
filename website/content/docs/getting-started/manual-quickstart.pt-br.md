---
title: Quickstart com aprovação manual
weight: 8
description: Aprenda o ciclo de revisão e aprovação em Kind ou EKS.
---

Escolha um ambiente e siga o mesmo guia até a limpeza. As duas prévias usam aprovação manual gerenciada e aguardam homologação em ambiente limpo. Revise o plano em texto no terminal e decida se o workflow pode prosseguir.

- **[Quickstart Kind · sem AWS]({{< relref "/docs/getting-started/quickstart" >}})** — crie um ConfigMap com OpenTofu em um cluster local descartável. Basta o kubectl para revisar e decidir.
- **[Quickstart EKS · AWS]({{< relref "/docs/eks-labs" >}})** — crie um Security Group com Terraform em um EKS existente. Use uma conta AWS descartável, com permissões amplas para o runner, o plugin e acesso HTTPS ao Argo Server. Há custos de AWS.

O restante desta página explica como reconhecer o gate na CLI. No Kind, o plugin é opcional.

## Acompanhe e revise

Com a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) instalada, substitua STACK e NAMESPACE pelos valores reais:

```bash
kubectl iacstack status STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

Use o nome exato do step de plan. Confirme que o recurso ainda não foi criado enquanto o gate aguarda. Em aprovação gerenciada, consulte o plano com `kubectl iacstack plan STACK -n NAMESPACE` e use seu ID exato ao aprovar ou rejeitar. Não use esses comandos para gates legados; siga a receita correspondente.

### Diferencie gate legado e gerenciado

No gate nativo, a espera pertence ao Argo; no gerenciado, o controller registra a aprovação pendente associada ao plano e à execução. Uma stack em `Waiting` não comprova que está pronta para aprovação pela CLI. Consulte:

```bash
kubectl -n NAMESPACE get iacstack STACK -o json |
  jq '.status | {capabilities, approval: .execution.approval}'
```

Em um workflow gerenciado compatível, com acesso ao artefato, use `kubectl iacstack plan STACK -n NAMESPACE` para consultar o plano pendente. A decisão exige o ID exato do plano revisado, não um ID ilustrativo. Siga o [procedimento de revisão vinculada ao snapshot](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) e confira os campos exigidos pelo template. Após revisar, substitua os placeholders e execute **uma** decisão:

```bash
kubectl iacstack approve STACK -n NAMESPACE --plan-id "$REVIEWED_ID"
# Ou rejeite em vez de aprovar:
kubectl iacstack reject STACK -n NAMESPACE --plan-id "$REVIEWED_ID"
```

Inclua `--field KEY=VALUE` conforme o contrato do gate. Se a execução ou plano mudou, reinicie a revisão. Estes comandos não convertem um gate legado em gerenciado. Não altere nodes internos do Argo para contornar a autorização.

## Verifique e limpe

Após aprovação, aguarde o resultado e confira o ConfigMap ou Security Group no alvo. Após rejeição, confirme que a mutação não ocorreu. Não confunda aprovação com autorização técnica de apply.

Use a limpeza da receita [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) ou [EKS]({{< relref "/docs/eks-labs" >}}#cleanup). Retain não remove recursos AWS automaticamente.

## Próximos passos

[Direct e OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/drift-inspection" >}}) · [RunRequest]({{< relref "/docs/tutorials/event-run-inspection" >}}).

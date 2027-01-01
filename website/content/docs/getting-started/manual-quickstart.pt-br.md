---
title: Comandos para aprovação manual
weight: 8
description: Revise um plano e aprove ou rejeite a mudança no Kubernetes.
---

Use estes comandos para acompanhar uma stack existente. Para instalar o ambiente e criar a primeira stack, escolha um [Quickstart]({{< relref "/docs/getting-started" >}}) e siga o guia até a limpeza.

Nos Quickstarts, o plugin lê a revisão pela API do Kubernetes. O Argo a inclui no Workflow e o Tekton usa um Secret imutável. Para um perfil com artefatos externos do Argo, configure acesso HTTPS privado.

## Acompanhe e revise

Com a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) instalada, substitua STACK e NAMESPACE pelos valores reais:

```bash
kubectl get iacstack STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

A tabela mostra `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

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

Após aprovação, aguarde o resultado e confira a página do NGINX ou o bucket S3 no alvo. Após rejeição, confirme que a mutação não ocorreu. Não confunda aprovação com autorização técnica de apply.

Use a limpeza para [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) ou [EKS]({{< relref "/docs/eks-labs/s3" >}}#cleanup). Retain não remove recursos AWS automaticamente.

## Próximos passos

[Direct e OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [RunRequest]({{< relref "/docs/reference/run-requests" >}}).

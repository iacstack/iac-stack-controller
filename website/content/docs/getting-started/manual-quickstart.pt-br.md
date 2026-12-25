---
title: Quickstart com aprovação manual
weight: 8
description: Aprenda o ciclo de revisão e aprovação em Kind ou EKS.
---

Este é o roteiro de aprendizado recomendado. Os manifests simplificados com aprovação gerenciada como primeiro provisionamento ainda dependem de homologação. Os links abaixo apontam para os procedimentos existentes; não são uma nova receita executável homologada.

## 1. Prepare o ambiente

- **Kind:** [bootstrap local]({{< relref "/docs/getting-started/quickstart" >}}), sem AWS. O bootstrap atual cria um ConfigMap por apply direto.
- **EKS:** [prepare o sandbox]({{< relref "/docs/eks-labs" >}}), incluindo Pod Identity, state S3 e artifacts. Não execute o exercício Direct antes do Manual.
- **Cluster existente:** [instale com Helm]({{< relref "/docs/getting-started/helm" >}}) e configure o workflow e as permissões de [aprovação]({{< relref "/docs/operations/approval" >}}).

## 2. Registre o workflow e solicite infraestrutura

Siga a receita de [Kind]({{< relref "/docs/kind-labs" >}}#1-aprovação-manual) ou [EKS]({{< relref "/docs/eks-labs/manual-approval" >}}). Confira o alias, a identidade do runner, a versão e o namespace antes de aplicar a stack.

## 3. Acompanhe e revise

Com a [CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) instalada, substitua STACK e NAMESPACE pelos valores reais:

```bash
kubectl iacstack status STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

Use o nome exato do step de plan. Confirme que o recurso ainda não foi criado enquanto o gate aguarda. Em aprovação gerenciada, consulte o plano com `kubectl iacstack plan STACK -n NAMESPACE` e use seu ID exato ao aprovar ou rejeitar. Não use esses comandos para gates legados; siga a receita correspondente.

## 4. Verifique e limpe

Após aprovação, aguarde o resultado e confira o ConfigMap ou Security Group no alvo. Após rejeição, confirme que a mutação não ocorreu. Não confunda aprovação com autorização técnica de apply.

Use a limpeza da receita [Kind]({{< relref "/docs/kind-labs" >}}) ou [EKS]({{< relref "/docs/eks-labs/cleanup" >}}). Retain não remove recursos AWS automaticamente.

## Próximos passos

[Direct e OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/drift-inspection" >}}) · [RunRequest]({{< relref "/docs/tutorials/event-run-inspection" >}}).

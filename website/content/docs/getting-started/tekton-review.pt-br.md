---
title: Tekton · aprovação e limpeza
description: Confira a revisão vinculada ao PipelineRun e destrua somente o alvo do laboratório.
weight: 19
---

Continue no shell do Quickstart. Use este procedimento para cada novo plano de criação, reparo ou destruição.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Leia o plano {#review}

```bash
NS=platform-system
tekton_review_identity() {
  kubectl -n "$NS" get iacstack "$STACK" -o json |
    jq -er '.status.execution | select(.approval.pending and .approval.workflowUID==.workflowUID and (.approval.planID | length)>0)
      | [.workflowUID,.approval.planID] | join(":")'
}
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=5m
kubectl iacstack steps "$STACK" -n "$NS"
REVIEW=$(tekton_review_identity)
kubectl iacstack plan "$STACK" -n "$NS"
```

O kit v1 mostra a operação, a contagem de ações e os SHAs de módulo e scripts. Confira também a intenção, a fonte revisada e o alvo real. Para criar, espere `create: 1` com `operation=apply`. Para remover, espere `delete: 1` com `operation=destroy`. Para corrigir a tag, espere apenas `update: 1`. Em caso de erro, alvo incerto, revisão vencida ou divergência, pare.

## Aprove somente a revisão conferida {#tekton-approve}

Para recusar, troque `approve` por `reject`. Um plano recusado não cria nem destrói o recurso. Pare e confira o resultado.

```bash
test "$(kubectl config current-context)" = "$CTX"
test -n "$REVIEW"
test "$REVIEW" = "$(tekton_review_identity)"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "${REVIEW#*:}"
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -e --arg uid "${REVIEW%%:*}" '.status.execution | select(.workflowUID==$uid)
    | {result,reason,closure,workflowUID}'
kubectl iacstack status "$STACK" -n "$NS"
```

Exija `Ready` na aplicação ou `Destroyed` na remoção, com `Verified` e `Confirmed`. Se o UID mudou, consulte a execução pelo histórico. Para diagnosticar use `kubectl iacstack logs "$STACK" -n "$NS" --step plan` ou `--step apply`. O gate é um CustomRun, sem pod próprio.

## Limpe o exemplo {#cleanup}

Confirme que a execução anterior terminou. Para S3 desligue primeiro o temporizador do teste. Compare o UID da ServiceAccount ou o ID e a VPC do grupo com os da criação. Solicite a destruição mantendo a mesma stack e o state.

```bash
test "$(kubectl config current-context)" = "$CTX"
case "$PROFILE" in
  pvc) test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "$SA_UID" ;;
  s3) test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
      test "$(aws ec2 describe-security-groups --group-ids "$SG_ID" --query 'SecurityGroups[0].VpcId' --output text)" = "$VPC_ID" ;;
  *) exit 1 ;;
esac
kubectl -n platform-system patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Volte ao [início da revisão](#review) e aprove o **novo** plano de remoção. Confirme `Destroyed / Verified / Confirmed` e a ausência do alvo pela API. `Retain` mantém o recurso se você apagar só a stack. Guarde os recibos.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system get iacstack "$STACK" -o json |
  jq -e '.status.execution | .result=="Destroyed" and .reason=="Verified" and .closure=="Confirmed"'
case "$PROFILE" in
  pvc) TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
       test -z "$TARGET" ;;
  s3) test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
      test "$(aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG_ID" \
        --query 'length(SecurityGroups)' --output text)" = 0 ;;
  *) exit 1 ;;
esac
kubectl -n platform-system delete iacstack "$STACK"
kubectl -n "$EXEC" delete pipeline "$WF"
```

A plataforma remove apenas PipelineRuns encerrados, revisões vencidas, permissões temporárias e volumes exclusivos após conferir a propriedade e os locks. Preserve o bucket versionado e o EKS compartilhado. Descarte somente o Kind criado para o teste.


## Remova o Kind descartável {#tekton-kind-cleanup}

Somente no Kind criado durante este guia, confirme o nome e o contexto antes de remover o cluster local.

```bash
test "$(kubectl config current-context)" = kind-tekton-lab &&
  kind delete cluster --name tekton-lab --kubeconfig "$KUBECONFIG"
```

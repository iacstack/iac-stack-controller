---
title: Limpe o laboratório manual do EKS
description: Confira a destruição antes de remover o volume de state e revogue o acesso temporário.
weight: 13
---

Volte à identidade do operador e ao terminal inicial. Use somente os IDs anotados no [preparo]({{< relref "/docs/eks-labs/manual-setup" >}}). Pare se houver divergência, execução ativa ou resultado incerto.

```bash
set -eo pipefail
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$ARGO_NS" get pvc
```

## 1. Solicite a destruição

Se **rejeitou a criação**, confirme `ApprovalRejected`, `Confirmed` e zero grupos. Vá para [revogar o acesso](#revoke). Preserve o PVC para revisão separada.

Se **aprovou a criação**, confirme o ID e a VPC do grupo. Excluir a stack com `Retain` mantém o grupo na AWS. Solicite um plano de destruição.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack "$STACK" -n "$NS" --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

[Revise e aprove o novo plano]({{< relref "/docs/eks-labs" >}}#review) apenas se ele remover o grupo exato. Volte aqui após aprovar. Em caso de rejeição, preserve o state e investigue o recurso.

## 2. Confirme a destruição antes de remover o state

Exija `Destroyed:Verified:Confirmed` e zero grupos. Se uma verificação falhar, mantenha o PVC e investigue. Anote o nome e a política de recuperação do volume.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.finishedAt}' --timeout=10m
RESULT=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.result}:{.status.execution.reason}:{.status.execution.closure}')
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
PV=$(kubectl -n "$ARGO_NS" get pvc iacstack-manual-sg-state -o jsonpath='{.spec.volumeName}')
test -n "$PV"
kubectl get pv "$PV"
```

Somente após essas verificações, exclua a stack e o state do lab verificado. A remoção do PVC é permanente.

Salve as evidências necessárias. Exclua os workflows concluídos pelo UID da stack para que os pods liberem o volume de estado.

```bash
test "$RESULT" = Destroyed:Verified:Confirmed
STACK_UID=$(kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl delete -f stack.yaml
kubectl -n "$ARGO_NS" delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n "$ARGO_NS" delete pvc iacstack-manual-sg-state --timeout=2m
kubectl get pv "$PV" --ignore-not-found
```

## 3. Revogue o acesso {#revoke}

Em caso de criação rejeitada, exclua apenas a stack rejeitada com `kubectl delete -f stack.yaml` após confirmar a ausência do grupo. Mantenha o PVC de state. Em seguida, siga os passos comuns abaixo.

Exclua o template e as permissões do runner. Confira a role e a associação antes de removê-las.

```bash
kubectl -n "$ARGO_NS" delete workflowtemplate iacstack-manual-aws-sg
kubectl delete -f "$LAB/quickstart-claim.yaml"
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f "$LAB/quickstart-runner.yaml"
```

Exclua a política inline e confirme que a lista está vazia. Remova a role temporária e verifique se a associação desapareceu.

```bash
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam list-role-policies --role-name "$ROLE_NAME" --query PolicyNames
aws iam delete-role --role-name "$ROLE_NAME"
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
```

## 4. Desinstale apenas as releases do lab

```bash
helm uninstall iacstack-controller -n "$NS"
helm uninstall argo-workflows -n "$ARGO_NS"
kubectl -n "$ARGO_NS" get pvc
```

O cluster original, os namespaces e os CRDs permanecem. Confira volumes retidos no EBS, inclusive workspaces temporários após falhas. Ainda pode haver cobrança. Nunca exclua o namespace para contornar a verificação do state. Se o preparo parou antes do fim, remova apenas recursos registrados.

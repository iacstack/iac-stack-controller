---
title: Lab avançado com S3 – Limpe o laboratório manual do EKS
description: Destrua apenas o grupo do lab, revogue permissões e remova as instalações exclusivas.
weight: 33
---

## Confira o ambiente antes de limpar {#eks-cleanup-preflight}

Volte à identidade do operador e ao terminal inicial. Use somente os IDs anotados no [preparo]({{< relref "/docs/eks-labs/s3-setup" >}}). Pare se houver divergência, execução ativa ou resultado incerto.

```bash
set -eo pipefail
aws s3api head-bucket --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack status manual-approval-security-group -n platform-system
```

## 1. Destrua o grupo se foi criado {#eks-destroy}

Pule este passo se rejeitou a criação. Caso contrário, confira ID e VPC do grupo e solicite a destruição. Com `Retain`, excluir a stack primeiro deixa o grupo na AWS.

```bash
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl get iacstack manual-approval-security-group -n platform-system -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
aws ec2 describe-security-groups --group-ids "$SG_ID" --output json |
  jq -e --arg vpc "$LAB_VPC_ID" '.SecurityGroups[0] |
    .VpcId == $vpc and .GroupName == "iacstack-lab-manual-sg"'
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack manual-approval-security-group -n platform-system --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

[Revise e aprove o novo plano]({{< relref "/docs/eks-labs/s3" >}}#review) apenas se ele remover o grupo exato. Volte aqui após aprovar. Aguarde `Destroyed`.

Espere `0 to add, 0 to change, 1 to destroy`. Compare o ID do grupo com o que você guardou. Se o destroy for recusado, o grupo permanece. Nesse caso, pare e preserve o estado. Após a aprovação, execute como operador.

```bash
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
kubectl get iacstack manual-approval-security-group -n platform-system -o json |
  jq -e --arg uid "$STACK_UID" --arg wf "$WORKFLOW_UID" --argjson gen "$GEN" '
    .metadata.uid == $uid and
    .metadata.generation == $gen and .status.observedGeneration == $gen and
    .status.execution.workflowUID == $wf and .status.execution.reason == "Verified" and
    .status.execution.result == "Destroyed" and .status.execution.closure == "Confirmed"'
test "$(aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG_ID" \
  --query 'length(SecurityGroups)' --output text)" = 0
```

## 2. Confirme o encerramento e a ausência {#eks-verify-cleanup}

Como operador, exija destruição confirmada ou criação rejeitada e zero grupos com o nome do lab. Preserve state e permissões para investigação se uma verificação falhar.

```bash
kubectl iacstack status manual-approval-security-group -n platform-system
kubectl get iacstack manual-approval-security-group -n platform-system -o json | jq -e '
  .metadata.generation == .status.observedGeneration and
  (.status | .execution.closure == "Confirmed" and
  (.execution.result == "Destroyed" or (.execution.intent.operation == "apply" and .result.reason == "ApprovalRejected")))'
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
```

Antes de revogar acessos, confirme que não há lock ativo. Se houver, preserve os recursos e investigue a operação.

```bash
test "$(aws s3api list-objects-v2 --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --prefix "states/manual-approval-security-group/terraform.tfstate.tflock" --query KeyCount --output text)" = 0
```

## 3. Remova a stack e as permissões do runner {#eks-revoke-runner}

Confira a propriedade antes de cada exclusão. Se o preparo parou antes do fim, remova apenas o que criou.

```bash
unset IACSTACK_ARGO_TOKEN IACSTACK_ARGO_URL CURL_CA_BUNDLE
test "$(kubectl get iacstack manual-approval-security-group -n platform-system -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl delete -f stack.yaml
kubectl delete -f workflow.yaml
kubectl delete -f "$LAB/quickstart-claim.yaml"
```

## Somente para instalação nova da plataforma {#dedicated-only}

Pule todas as etapas restantes em uma plataforma já preparada.


Exclua a associação do runner e apenas as duas políticas inline criadas aqui. Pare se houver outras permissões.

```bash
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f "$LAB/quickstart-runner.yaml"
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3
test "$(aws iam list-role-policies --role-name "$ROLE_NAME" --query 'length(PolicyNames)' --output text)" = 0
test "$(aws iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'length(AttachedPolicies)' --output text)" = 0
aws iam delete-role --role-name "$ROLE_NAME"
```

## 4. Revogue a leitura e desinstale {#eks-revoke-reader}

Confira a identidade de leitura exclusiva antes de excluí-la.

```bash
test "$(aws iam get-role --role-name "$READER_ROLE" --query Role.Arn --output text)" = "$READER_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$READER_ID" --query association.roleArn --output text)" = "$READER_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID"
aws iam delete-role-policy --role-name "$READER_ROLE" --policy-name lab-review
aws iam delete-role --role-name "$READER_ROLE"
```

Desinstale apenas as releases do lab. Confirme que os dois IDs de associação desapareceram.

Encerre o túnel com Ctrl+C no segundo terminal. Encerre o acesso temporário de revisão conforme a política da plataforma. Proteja as evidências retidas e descarte a chave e o certificado do laboratório após o uso.

```bash
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
kubectl -n argo-workflows delete secret quickstart-argo-tls
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
aws s3api list-object-versions --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" --query 'length(Versions || `[]`)'
```

O cluster original, os CRDs e o bucket versionado permanecem. Os custos continuam. Quando a retenção permitir, cancele uploads multipart incompletos e remova versões e marcadores de exclusão **apenas deste bucket do lab** no console S3, exclua o bucket vazio e confirme a ausência. Siga o processo da plataforma para o cluster.

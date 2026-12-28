---
title: Quickstart Tekton · EKS com S3
description: Crie um Security Group sem regras com Terraform e use o S3 como backend do state.
weight: 17
---

**v0.8.5 · Tekton Pipelines** Crie um Security Group sem regras com Terraform e use o S3 como backend do state.

Use uma pasta privada vazia no Bash em Linux/WSL amd64. Mantenha o terminal aberto e pare se algo falhar. Use kubectl, Helm 3+, curl, jq, unzip e sha256sum.

Use sed, commit revisado do kit HTTPS e digest de runner estendido compatível com 0.8.5 com Git, Python 3, kubectl e iacstack. A imagem base sozinha é insuficiente.

Use uma sandbox AWS dedicada com kubectl já conectado ao EKS, AWS CLI v2 autenticada e `AWS_REGION` definida na região do cluster. Confira conta e VPC. Reserve o nome `iacstack-lab-manual-sg` nessa VPC e um estado novo. Há custos na AWS.

Use uma StorageClass dinâmica RWO em nós Linux amd64.

Reserve `tekton-s3/qs-s3`, bucket privado criptografado e versionado e Pod Identity com tags de sessão para estado. O plano exige PVC.

## 1. Prepare a sessão

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Instalar a CLI se necessário · v0.8.5" >}}

```bash
set -euo pipefail
umask 077
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
CTX=$(kubectl config current-context)
PROFILE=s3
read -rp 'StorageClass: ' SC
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
read -rp 'EKS: ' EKS_CLUSTER
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
```

Informe um bucket dedicado ou pule a pergunta e crie um abaixo.

```bash
read -rp 'Bucket S3: ' BUCKET
```

{{< quickstart-extra "Operador · criar o bucket" >}}

```bash
LAB_ID=$(date +%s)
BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --query Status --output text
aws s3api get-public-access-block --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
aws s3api get-bucket-encryption --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query 'ServerSideEncryptionConfiguration.Rules[].ApplyServerSideEncryptionByDefault.SSEAlgorithm'
```

{{< /quickstart-extra >}}

## 2. Instale o Tekton e o controller

Reutilize o perfil da plataforma se for compatível. Em cluster novo execute os painéis de instalação na ordem. Mantenha Controller e stacks em `platform-system`.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Preparar o kit e runner estendido" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Instalar Tekton Pipelines 1.18.0" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Instalar Controller, permissões e PVCs" >}}

{{< lab-file "tekton-lab/s3-values.yaml" >}}

{{< lab-file "tekton-lab/s3-prereqs.yaml" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-s3-prereqs" "" "Operador · nova role IAM temporária e Pod Identity" >}}

Em perfil pronto, confira a identidade do runner, as permissões e o armazenamento antes de seguir.

Confirme que o nome do alvo e o estado pertencem apenas a este lab.

## 3. Gere, valide e registre a Pipeline

O YAML recolhido é ilustrativo. Gere o `workflow.yaml` com seus valores e confira esse arquivo antes de aplicá-lo.

{{< lab-file "tekton-lab/eks-pipeline-example.yaml" >}}

```bash
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name tekton-sg --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output tekton-sg
kubectl iacstack contract validate "tekton-sg/workflow.yaml"
cat "tekton-sg/workflow.yaml"
```

Confira digest da imagem, revisão da origem, conta e backend. Registre a Pipeline revisada.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n tekton-s3 create -f "tekton-sg/workflow.yaml"
```

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Confira a intenção gerada antes de enviá-la. O `workflowRef.name` deve corresponder a `tekton-sg` e a origem deve usar o commit revisado do kit.

{{< lab-file "tekton-lab/s3-stack.yaml" >}}

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Crie a stack e confira o status inicial. O PipelineRun vai aguardar sua decisão em um CustomRun.

```bash
STACK_UID=$(kubectl create -f "$SESSION/stack.yaml" -o jsonpath='{.metadata.uid}')
```

{{< quickstart-extra "Conferir a Pod Identity nos novos pods do runner" >}}

Confira a PipelineRun atual após os pods iniciarem. Pare se faltarem a conta ou as variáveis injetadas.

```bash
RUN=$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.status.execution.workflow}')
test -n "$RUN"
kubectl -n tekton-s3 get pods -l "tekton.dev/pipelineRun=$RUN" -o json |
  jq -e '[.items[].spec | select(.serviceAccountName=="qs-s3") | .containers[] | select(.name|startswith("step-"))] |
    length>0 and all(.[]; [.env[]?.name] | contains(["AWS_CONTAINER_CREDENTIALS_FULL_URI","AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"]))'
```

{{< /quickstart-extra >}}

## 5. Revise o plano pendente {#review}

```bash
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack manual-approval-security-group -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan manual-approval-security-group -n platform-system
```

Confira operação, destino e revisões. Exija uma criação, uma exclusão no destroy ou só a atualização da tag no drift. O CustomRun aguarda a decisão.

### Decide once {#decision}

Aprove só o que revisou. Para recusar, use `reject` e pare. Se o contexto ou os IDs mudarem, reinicie a revisão. A autorização técnica e o claim do runner continuam obrigatórios.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$STACK_UID:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve manual-approval-security-group -n platform-system --plan-id "$PLAN_ID"
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n platform-system get iacstack manual-approval-security-group -o json |
  jq -e --arg w "$WORKFLOW_UID" '.status.execution | select(.workflowUID==$w and .reason=="Verified" and .closure=="Confirmed") | {result,reason,closure}'
```

Exija `Ready` na criação ou `Destroyed` na remoção, com `Verified / Confirmed`. Pare diante de qualquer outro resultado.

## 6. Confira o recurso {#verified}

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
GROUP=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --output json)
SG_ID=$(jq -er '.SecurityGroups | select(length==1) | .[0] |
  select(.IpPermissions==[] and .IpPermissionsEgress==[]) | .GroupId' <<<"$GROUP")
jq '.SecurityGroups[] | {GroupId,VpcId,Tags}' <<<"$GROUP"
```

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-state" "tekton-drift-test" >}}

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-drift-test" "" "Opcional · corrija a alteração de uma tag" >}}

## 7. Destrua e limpe {#cleanup}

Pare qualquer agendamento de teste. Retain mantém recursos se você apagar a stack primeiro.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(aws ec2 describe-security-groups --group-ids "$SG_ID" --query 'SecurityGroups[0].VpcId' --output text)" = "$VPC_ID"
kubectl -n platform-system patch iacstack manual-approval-security-group --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repita a [etapa 5](#review) com **novos IDs** só para esta exclusão. Exija Destroyed, Verified e Confirmed. Preserve as evidências se houver dúvida.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.status.execution.result}:{.status.execution.workflowUID}')" = "Destroyed:$WORKFLOW_UID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG_ID" --query 'length(SecurityGroups)' --output text)" = 0
test "$(aws s3api list-objects-v2 --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" --prefix "$STATE.tflock" --query KeyCount --output text)" = 0
kubectl -n platform-system delete iacstack manual-approval-security-group
kubectl -n tekton-s3 delete pipeline tekton-sg
```

A plataforma remove só execuções, revisões, permissões e volumes dedicados após conferir propriedade e locks. Preserve recursos compartilhados.
Mantenha o bucket versionado conforme a retenção. O operador revoga o acesso temporário após conferir a propriedade.

{{< quickstart-extra "Somente para a role criada acima" >}}

```bash
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-state
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam delete-role --role-name "$ROLE_NAME"
```

{{< /quickstart-extra >}}

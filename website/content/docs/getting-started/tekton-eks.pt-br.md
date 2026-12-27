---
title: Quickstart Tekton · EKS com S3
description: Crie um Security Group sem regras com Terraform e use o S3 como backend do state.
weight: 17
---

**v0.8.5 · Tekton Pipelines** Crie um Security Group sem regras com Terraform e use o S3 como backend do state.

Abra o Bash numa pasta vazia no Linux/WSL amd64 com kubectl, Helm 3+, curl, sed, jq, unzip e sha256sum. Pare se houver erro. Tenha em mãos **URL HTTPS do kit, SHA do commit e digest da imagem do runner estendido**. A imagem básica não inclui Python 3 nem kubectl. Esse caminho dispensa Argo.

Use a AWS CLI v2 em uma conta de teste com EKS Pod Identity, bucket exclusivo, privado, criptografado e versionado e uma role IAM temporária. Há custos na AWS. O plano usa um PVC. O Terraform armazena o state no S3.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Plataforma · prepare o kit e o runner se necessário" >}}

## 1. Conecte-se ao cluster e confira a CLI

Confira a conta, a região, a VPC e o endpoint com os dados do lab. Espere `ACTIVE`.

```bash
set -euo pipefail
umask 077
export AWS_PAGER=""
read -rp 'AWS region: ' AWS_REGION
export AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
read -rp 'S3 bucket: ' BUCKET
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Conecte-se com um [kubeconfig](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html) novo. Exija versionamento, criptografia, todos os bloqueios de acesso público e nenhum grupo com o nome do lab.

```bash
export KUBECONFIG="$PWD/tekton-eks.yaml"
test ! -e "$KUBECONFIG"
aws eks update-kubeconfig --name "$EKS_CLUSTER" --kubeconfig "$KUBECONFIG"
CTX=$(kubectl config current-context)
test "$CTX" = "$ARN"
VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
for check in get-bucket-versioning get-bucket-encryption get-public-access-block; do
  aws s3api "$check" --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
done
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
PROFILE=s3
```

Escolha uma StorageClass que provisione volumes ReadWriteOnce.

```bash
kubectl get nodes
kubectl get storageclass
read -rp 'StorageClass: ' SC
kubectl get storageclass "$SC"
```

Pule a instalação se `kubectl iacstack version` já mostra `kubectl-iacstack v0.8.5`.

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Instale o plugin v0.8.5" >}}

## 2. Instale o Tekton e o controller

Use os blocos de instalação só para os componentes que faltam no lab isolado. Se a plataforma já fornece perfil, conta do runner, RBAC e PVCs, confira os dados e pule a instalação do perfil.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Instale o Tekton Pipelines 1.18.0 em cluster novo" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Instale o controller, as permissões e os volumes em cluster novo" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-s3-prereqs" "" >}}

## 3. Gere, valide e registre a Pipeline

O YAML recolhido é ilustrativo. Gere o `workflow.yaml` com seus valores e confira esse arquivo antes de aplicá-lo.

{{< lab-file "tekton-lab/eks-pipeline-example.yaml" >}}

```bash
WF=tekton-sg EXEC=tekton-s3 STACK=manual-approval-security-group
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name "$WF" --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
cat "$WF/workflow.yaml"
```

Confira o digest da imagem, o SHA, a conta e o backend. O teste C09 é offline. Após revisar, registre só a Pipeline no cluster.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Envie a intenção da stack

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

Confira a intenção gerada antes de enviá-la. O `workflowRef.name` deve corresponder a `$WF` e a origem deve usar o commit revisado do kit.

{{< lab-file "tekton-lab/s3-stack.yaml" >}}

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Crie a stack e confira o status inicial. O PipelineRun vai aguardar sua decisão em um CustomRun.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
```

## 5. Revise e aprove o plano

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

## 6. Confira o recurso {#verified}

```bash
SG_ID=$(aws ec2 describe-security-groups --region "$AWS_REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].GroupId' --output text)
[[ "$SG_ID" =~ ^sg-[a-f0-9]+$ ]]
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "$SG_ID" \
  --query 'SecurityGroups[].[GroupId,VpcId,length(IpPermissions),length(IpPermissionsEgress),Tags]'
```

Exija um único grupo com zero regras de entrada e saída. Confira o state e o teste opcional de drift abaixo.

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-state" "tekton-drift-test" >}}

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-drift-test" "" "Opcional · corrija a alteração de uma tag" >}}

## 7. Destrua o recurso e limpe o laboratório

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

Após conferir o state e os locks, peça à plataforma que remova a associação de Pod Identity e a role temporárias. Preserve o bucket versionado até o responsável autorizar a remoção.

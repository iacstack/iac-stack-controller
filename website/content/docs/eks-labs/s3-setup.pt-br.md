---
title: Lab avançado com S3 – Prepare o sandbox EKS
description: Configure backend privado, identidade do workflow e acesso à revisão do quickstart manual.
weight: 31
---

**Prévia da v0.7.0.** Comece somente após a publicação e a [verificação do plugin]({{< relref "/docs/getting-started/install-cli" >}}). Use uma pasta nova no Linux ou WSL com Bash, AWS CLI v2, kubectl, Helm 3+, curl, sed, jq e sha256sum.

> Use uma conta AWS descartável e um cluster EKS Auto Mode exclusivo. O runner temporário recebe **AmazonEC2FullAccess e AmazonS3FullAccess**. Quem puder executar pods com essa identidade poderá alterar ou excluir recursos de toda a conta. Isole o laboratório de outros workloads, dados e acessos entre contas. Há custos de AWS. Em produção, use [privilégio mínimo]({{< relref "/docs/eks-labs/s3-troubleshooting" >}}#least-privilege).

Exija EKS Pod Identity com tags de sessão, nós Linux amd64, acesso a GitHub, GHCR, Terraform Registry e AWS, e namespaces livres. Combine com a plataforma um acesso HTTPS privado confiável ao Argo Server e um token temporário de revisão. O Helm sozinho não fornece esse acesso. O operador precisa instalar recursos no cluster e gerenciar roles IAM, PassRole, S3 e associações do EKS.

## 1. Confirme a identidade antes de criar recursos

Selecione as credenciais e o kubeconfig do sandbox. Execute um bloco por vez. Pare se houver erro. Anote os nomes e IDs em local privado para a [limpeza]({{< relref "/docs/eks-labs/s3-cleanup" >}}).

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
read -rp 'AWS region: ' AWS_REGION
export AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
kubectl config current-context
aws sts get-caller-identity
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Exija `ACTIVE`. Confira conta, região, VPC e endpoint com os registros do lab. As verificações exigem o ARN do cluster no kubeconfig.

```bash
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.7.0"
```

Confira se já existem recursos. Espere nenhum namespace do lab e zero grupos com o mesmo nome.

```bash
VERSION=v0.7.0
NS=platform-system
STACK=manual-approval-security-group
ARGO_NS=argo-workflows
SA=iacstack-aws-sg
kubectl get namespace "$NS" "$ARGO_NS" --ignore-not-found
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)'
```

## 2. Crie um bucket privado com versionamento

O Terraform grava state e lock em `states/`. O Argo grava artefatos privados em `artifacts/`. Espere `Enabled`.

```bash
LAB_ID=$(date +%s)
IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$IACSTACK_BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --query Status --output text
```

## 3. Instale Argo e a conta do runner

Instale o Argo Workflows com autenticação do cliente. Mantenha o Argo Server interno.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --create-namespace \
  --set server.secure=true --set 'server.authModes[0]=client' --wait --timeout 5m
```

[Confira os manifestos](https://github.com/iacstack/iac-stack-controller/tree/49baf4b2eea68ce813a2256cd48c59e602c1d0d4/website/static/examples/eks-lab). A conta do runner pode criar e atualizar resultados das etapas.

```bash
REF=49baf4b2eea68ce813a2256cd48c59e602c1d0d4
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
kubectl apply -f "$LAB/quickstart-runner.yaml"
kubectl -n "$ARGO_NS" get serviceaccount "$SA"
```

## 4. Crie a role temporária do runner

Revise as [condições das tags de sessão](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Confira o cluster, namespace e a conta do runner.

```bash
curl -fsSL "$LAB/quickstart-trust.json" -o trust-template.json
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SA/" trust-template.json > trust.json
cat trust.json
```

Crie a role e confira o ARN.

```bash
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

Anexe acesso total a [EC2](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonEC2FullAccess.html) e [S3](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonS3FullAccess.html) **somente neste lab descartável**. Espere apenas essas duas políticas.

```bash
EC2_POLICY=arn:aws:iam::aws:policy/AmazonEC2FullAccess
S3_POLICY=arn:aws:iam::aws:policy/AmazonS3FullAccess
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$EC2_POLICY"
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$S3_POLICY"
aws iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'AttachedPolicies[].PolicyArn'
```

Associe a role ao runner e anote o ID da associação.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s %s\n' "$ROLE_ARN" "$ASSOC_ID" "$IACSTACK_BUCKET"
```

Confira conta de serviço, role e tags de sessão ativas.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 5. Permita que o Argo Server leia a revisão

Use uma role separada que leia só `artifacts/aws-sg/*/review.txt`. Preserve a privacidade do plano salvo e do state. Confira as duas políticas antes de prosseguir.

```bash
SERVER_SA=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}')
[[ -n "$SERVER_SA" && "$SERVER_SA" != default && "$SERVER_SA" != "$SA" ]] || exit 1
READER_ROLE="iacstack-lab-review-$LAB_ID"
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SERVER_SA/" trust-template.json > reader-trust.json
curl -fsSL "$LAB/quickstart-reader.json" | sed "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" > reader.json
cat reader-trust.json reader.json
```

Crie a role de leitura e conceda a política de revisão.

```bash
READER_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --assume-role-policy-document file://reader-trust.json --query Role.Arn --output text)
aws iam put-role-policy --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --policy-name lab-review --policy-document file://reader.json
```

Associe a role de leitura e confirme a identidade do servidor.

```bash
READER_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SERVER_SA" \
  --role-arn "$READER_ARN" --query association.associationId --output text)
printf '%s %s\n' "$READER_ARN" "$READER_ID"
```

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

Reinicie somente esse servidor dedicado para ativar o Pod Identity.

```bash
kubectl -n "$ARGO_NS" rollout restart deployment/argo-workflows-server
kubectl -n "$ARGO_NS" rollout status deployment/argo-workflows-server --timeout=5m
```

## 6. Prepare dois manifestos locais

Confira o checksum do template antes de preencher os dados do lab. O runner baixa a [configuração Terraform](https://github.com/iacstack/iac-stack-controller/blob/cf03c988831ea640e7a9899b109e499ba6b5aa9a/website/static/examples/eks-lab/terraform/security-group/main.tf) da revisão fixada.

```bash
curl -fsSL "$LAB/quickstart-manual.yaml" -o quickstart-manual.yaml
echo 'a9b79bd7e6a4068eae3be47798c94f60b77c928e5c4c5b2587b5b724047cc169  quickstart-manual.yaml' | sha256sum -c -
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" \
  -e "s/LAB_REGION/$AWS_REGION/g" -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-manual.yaml > workflow.yaml
curl -fsSL "$LAB/quickstart-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat stack.yaml
```

Confira a VPC e o alias `manual-aws-sg`. Volte ao [quickstart]({{< relref "/docs/eks-labs/s3" >}}) neste terminal. Mantenha esses arquivos privados.

## Permissões do revisor {#reviewer}

Após instalar o controller, rode estas verificações como revisor. Exija `yes` em todas. Volte à identidade do operador antes de enviar a stack.

```bash
kubectl auth can-i get iacstacks.iacstack.io -n "$NS"
kubectl auth can-i watch iacstacks.iacstack.io -n "$NS"
kubectl auth can-i list iacstacks.iacstack.io -n "$NS"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i list pods -n "$ARGO_NS"
kubectl auth can-i get pods -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

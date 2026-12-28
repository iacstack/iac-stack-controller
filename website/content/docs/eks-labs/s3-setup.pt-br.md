---
title: Lab avançado com S3 – Prepare o sandbox EKS
description: Configure backend privado, identidade do workflow e acesso à revisão do quickstart manual.
weight: 31
---

**v0.8.5.** Comece após a [verificação do plugin]({{< relref "/docs/getting-started/install-cli" >}}). Use uma pasta nova no Linux ou WSL com Bash, AWS CLI v2, kubectl, Helm 3+, curl, sed, jq, OpenSSL 1.1.1+ e sha256sum.

> Use uma conta descartável e um cluster EKS Auto Mode exclusivo. Há custos de AWS. Isole o bucket e limite o uso da ServiceAccount. [Confira as permissões de EC2 e S3]({{< relref "/docs/eks-labs/s3-troubleshooting" >}}#least-privilege).

Exija EKS Pod Identity com tags de sessão, nós Linux amd64, acesso a GitHub, GHCR, Terraform Registry e AWS, e namespaces livres. Combine com a plataforma um acesso HTTPS privado confiável ao Argo Server e um token temporário de revisão. O Helm sozinho não fornece esse acesso. O operador precisa instalar recursos no cluster e gerenciar roles IAM, PassRole, S3 e associações do EKS.

## 1. Confirme a identidade antes de criar recursos {#eks-identity}

Selecione as credenciais do sandbox. Use um [kubeconfig do EKS](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html) separado para esta sessão. Execute um bloco por vez. Pare se houver erro. Anote os nomes e IDs em local privado para a [limpeza]({{< relref "/docs/eks-labs/s3-cleanup" >}}).

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
read -rp 'AWS region: ' AWS_REGION
export AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
aws sts get-caller-identity
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Exija `ACTIVE`. Confira conta, região, VPC e endpoint com os registros do lab. As verificações exigem o ARN do cluster no kubeconfig.

```bash
export KUBECONFIG="$PWD/argo-eks.yaml"
test ! -e "$KUBECONFIG"
aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER" --kubeconfig "$KUBECONFIG"
kubectl config current-context
kubectl get nodes
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
```

Confira se já existem recursos. Espere nenhum namespace do lab e zero grupos com o mesmo nome.

```bash
VERSION=v0.8.5
NS=platform-system
STACK=manual-approval-security-group
ARGO_NS=argo-workflows
SA=iacstack-aws-sg
EXISTING=$(kubectl get namespace "$NS" "$ARGO_NS" --ignore-not-found -o name)
test -z "$EXISTING"
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)'
```

## 2. Crie um bucket privado com versionamento {#eks-bucket}

O Terraform grava state e lock em `states/`. O Argo grava artefatos privados em `artifacts/`. Espere `Enabled`.

```bash
LAB_ID=$(date +%s)
IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$IACSTACK_BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --query Status --output text
```

Confira proprietário, bloqueio de acesso público e criptografia padrão. Espere os quatro controles ativados e `AES256` (SSE-S3). Pare se o bucket exigir KMS.

```bash
aws s3api get-public-access-block --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
aws s3api get-bucket-encryption --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query 'ServerSideEncryptionConfiguration.Rules[].ApplyServerSideEncryptionByDefault.SSEAlgorithm'
```

## 3. Instale Argo e a conta do runner {#eks-argo}

Mantenha o servidor interno com autenticação de cliente. Para este laboratório descartável, crie um certificado de um dia para o túnel local. Proteja a chave privada e entregue somente o certificado ao revisor por um canal confiável.

```bash
kubectl create namespace "$ARGO_NS"
openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1,DNS:argo-workflows-server.argo-workflows.svc,DNS:argo-workflows-server.argo-workflows.svc.cluster.local' \
  -keyout argo.key -out argo.crt
kubectl -n "$ARGO_NS" create secret tls quickstart-argo-tls --cert=argo.crt --key=argo.key
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --set server.secure=true --set 'server.authModes[0]=client' \
  --set-string 'server.extraArgs[0]=--tls-certificate-secret-name=quickstart-argo-tls' \
  --wait --timeout 5m
```

[Confira os manifestos](https://github.com/iacstack/iac-stack-controller/tree/v0.8.5/website/static/examples/eks-lab). A conta do runner pode criar e atualizar resultados das etapas.

{{< lab-file "eks-lab/quickstart-runner.yaml" >}}

```bash
REF=v0.8.5
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
kubectl apply -f "$LAB/quickstart-runner.yaml"
kubectl -n "$ARGO_NS" get serviceaccount "$SA"
```

## 4. Crie a role temporária do runner {#eks-runner-role}

Revise as [condições das tags de sessão](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Confira o cluster, namespace e a conta do runner.

{{< lab-file "eks-lab/quickstart-trust.json" >}}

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

Confira as duas políticas inline antes de conceder acesso. A [política EC2](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-ec2.json) limita mudanças à VPC do lab e aos grupos com tags `Project=iacstack-lab` e `Purpose=aws-sg-validation`. Preserve as duas tags. Confira a conta, a região e a VPC.

{{< lab-file "eks-lab/quickstart-ec2.json" >}}

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

A [política S3](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-s3.json) permite acesso ao estado do workspace padrão, ao lock e a quatro caminhos de artefatos neste bucket exclusivo. Só o lock pode ser excluído pelo runner. Confira os nomes do bucket e dos objetos.

{{< lab-file "eks-lab/quickstart-s3.json" >}}

```bash
curl -fsSL "$LAB/quickstart-s3.json" -o s3-template.json
sed "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" s3-template.json > s3.json
cat s3.json
```

Conceda apenas essas duas políticas à nova role. Compare os documentos retornados com os arquivos locais. A lista de políticas gerenciadas anexadas deve estar vazia.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3 --policy-document file://s3.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3 --query PolicyDocument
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

## 5. Permita que o Argo Server leia a revisão {#eks-reader-role}

Use uma role separada que leia só `artifacts/aws-sg/*/review.txt`. Preserve a privacidade do plano salvo e do state. Confira as duas políticas antes de prosseguir.

{{< lab-file "eks-lab/quickstart-reader.json" >}}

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
test "$READER_ARN" = "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$READER_ROLE"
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

Um rollout concluído só confirma prontidão. Confira em cada pod ativo do servidor a conta leitora, as duas variáveis de Pod Identity e a montagem do token projetado. Não exiba credenciais. Se falhar, aguarde a propagação da associação, repita o restart e confira novamente antes de continuar.

```bash
SERVER_SELECTOR=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server -o json |
  jq -er '.spec.selector.matchLabels | to_entries | map(.key+"="+.value) | join(",") | select(length>0)')
kubectl -n "$ARGO_NS" get pods -l "$SERVER_SELECTOR" -o json |
  jq -e --arg sa "$SERVER_SA" '
    [.items[] | select(.metadata.deletionTimestamp == null)] |
    length > 0 and all(.[];
      .spec.serviceAccountName == $sa and
      any(.spec.containers[];
        ([.env[]?.name] | contains(["AWS_CONTAINER_CREDENTIALS_FULL_URI","AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"])) and
        any(.volumeMounts[]?; .mountPath == "/var/run/secrets/pods.eks.amazonaws.com/serviceaccount")
      ))'
```

## 6. Prepare dois manifestos locais {#eks-manifests}

Confira o checksum do template antes de preencher os dados do lab. O runner baixa a [configuração Terraform](https://github.com/iacstack/iac-stack-controller/blob/cf03c988831ea640e7a9899b109e499ba6b5aa9a/website/static/examples/eks-lab/terraform/security-group/main.tf) da revisão fixada.

```bash
curl -fsSL "$LAB/quickstart-manual.yaml" -o quickstart-manual.yaml
echo '4137d26bc74bd88c31ab473ecaea983896d7dc318fb51938fd49ca7e940746c6  quickstart-manual.yaml' | sha256sum -c -
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" \
  -e "s/LAB_REGION/$AWS_REGION/g" -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-manual.yaml > workflow.yaml
curl -fsSL "$LAB/quickstart-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat stack.yaml
```

Confira a VPC e o alias `manual-aws-sg`. Mantenha os arquivos privados e continue neste terminal.

## Permissões do revisor {#reviewer}

Após instalar o controller, rode estas verificações como revisor. Exija `yes` em todas. Volte à identidade do operador antes de enviar a stack.

```bash
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl auth can-i get iacstacks.iacstack.io -n "$NS"
kubectl auth can-i watch iacstacks.iacstack.io -n "$NS"
kubectl auth can-i list iacstacks.iacstack.io -n "$NS"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i list pods -n "$ARGO_NS"
kubectl auth can-i get pods -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

---
title: Prepare o sandbox EKS
description: Configure armazenamento EBS, identidade do workflow e acesso à revisão do quickstart manual.
weight: 11
---

**Prévia da v0.7.0.** Comece somente após a publicação e a [verificação do plugin]({{< relref "/docs/getting-started/install-cli" >}}). Use uma pasta nova no Linux ou WSL com Bash, AWS CLI v2, kubectl, Helm 3+, curl e sed.

> Use uma conta AWS descartável e um cluster EKS Auto Mode exclusivo. O runner temporário recebe permissões de EC2 para o lab. Somente operadores de confiança podem iniciar pods com essa identidade. Isole o laboratório de outros workloads, dados e acessos entre contas. Há custos de AWS. Em produção, use [privilégio mínimo]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#least-privilege).

Exija EKS Pod Identity com tags de sessão, nós Linux amd64, acesso a GitHub, GHCR, Terraform Registry e AWS, e namespaces livres. O operador precisa instalar recursos no cluster, criar e passar roles IAM e gerenciar associações de Pod Identity.

## 1. Confirme a identidade antes de criar recursos

Selecione as credenciais e o kubeconfig do sandbox. Execute um bloco por vez. Pare se houver erro. Anote os nomes e IDs em local privado para a [limpeza]({{< relref "/docs/eks-labs/manual-cleanup" >}}).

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

Confira se já existem recursos. Só continue se os dois testes confirmarem a ausência dos namespaces do lab e de grupos com o mesmo nome.

```bash
VERSION=v0.7.0
NS=platform-system
STACK=manual-approval-security-group
ARGO_NS=argo-workflows
SA=iacstack-aws-sg
IN_USE=$(kubectl get namespace "$NS" "$ARGO_NS" --ignore-not-found -o name)
test -z "$IN_USE"
MATCHES=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)
test "$MATCHES" = 0
```

## 2. Confira a StorageClass padrão

Exija uma única StorageClass EBS padrão com criptografia para um volume de state de 1 Gi e um workspace temporário de 1 Gi por execução. No Auto Mode, procure `ebs.csi.eks.amazonaws.com` e `WaitForFirstConsumer`. Se faltar a classe, pare e peça à plataforma que [configure o EBS para Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/create-storage-class.html).

```bash
kubectl get storageclass
kubectl get storageclass -o custom-columns=NAME:.metadata.name,ENCRYPTED:.parameters.encrypted,RECLAIM:.reclaimPolicy
```

## 3. Instale Argo e a conta do runner

Instale o Argo Workflows. A revisão usa a API Kubernetes.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --create-namespace \
  --set server.enabled=false --wait --timeout 5m
```

[Confira os manifestos](https://github.com/iacstack/iac-stack-controller/tree/98461494b6809c8b2dae3b0c7cd90cfa6f29624c/website/static/examples/eks-lab). A conta do runner pode criar e atualizar resultados das etapas.

```bash
REF=98461494b6809c8b2dae3b0c7cd90cfa6f29624c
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
LAB_ID=$(date +%s)
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

Confira a [política de EC2](https://github.com/iacstack/iac-stack-controller/blob/98461494b6809c8b2dae3b0c7cd90cfa6f29624c/website/static/examples/eks-lab/quickstart-ec2.json) antes de conceder acesso. Revise conta, região, VPC, ações e condições. As alterações do grupo exigem a VPC do lab e as tags `Project=iacstack-lab` e `Purpose=aws-sg-validation`. Preserve as duas. A validação no EKS está pendente.

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

Aplique a política inline apenas à nova role. Compare o documento retornado com `ec2.json`.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
```

Associe a role ao runner e anote o ID da associação.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s\n' "$ROLE_ARN" "$ASSOC_ID"
```

Confira namespace, conta de serviço e role. Exija `disableSessionTags` igual a `false`.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 5. Prepare o workflow e a stack

Baixe o template e a stack da revisão fixada. Substitua apenas os identificadores do sandbox. O workflow usa o PVC persistente `iacstack-manual-sg-state`. Reserve-o para uso exclusivo desta stack.

```bash
curl -fsSL "$LAB/quickstart-pvc.yaml" -o quickstart-pvc.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-pvc.yaml > workflow.yaml
curl -fsSL "$LAB/quickstart-pvc-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat stack.yaml
```

Confira a VPC e o alias `manual-aws-sg`. Volte ao [quickstart]({{< relref "/docs/eks-labs" >}}) neste terminal. Mantenha esses arquivos privados.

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

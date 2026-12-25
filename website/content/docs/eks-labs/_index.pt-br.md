---
title: Quickstart no EKS com aprovação manual
linkTitle: Quickstart EKS
description: Revise o plano no terminal e aprove a criação de um Security Group no EKS Auto Mode.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

[Todos os laboratórios]({{< relref "/docs/labs" >}})

Crie um Security Group na VPC do seu EKS Auto Mode. Primeiro você vê o plano. O Terraform só aplica a mudança depois que você aprova aquele plano e o controller autoriza a execução.

**Prévia para laboratório.** O teste anterior chegou a `Waiting` com aprovação nativa do Argo. Este novo exemplo usa `IaCStackApproval` desde o primeiro provisionamento. A política IAM e o ciclo completo ainda precisam de validação em um EKS limpo.

> **Use apenas uma conta AWS descartável.** Para simplificar o teste, o runner recebe permissões amplas de EC2 e S3. Quem consegue executar pods com a conta de serviço do runner pode usar essas permissões. Use um cluster exclusivo com operadores de confiança, sem outros workloads, dados ou acesso compartilhado a outras contas. Há custos de AWS. Em produção, restrinja cada role às ações e aos recursos necessários. [Privilégio mínimo](#least-privilege)

## Antes de começar

- Use um cluster descartável com EKS Pod Identity, nós Linux amd64 e acesso a GitHub, GHCR, Terraform Registry e APIs AWS. Reserve os namespaces `platform-system` e `argo-workflows` para o lab. Se já há um controller ou um catálogo de aliases, use outro cluster.
- Use Bash em uma pasta vazia, AWS CLI v2 autenticada, kubectl, Helm, curl, jq, sed e sha256sum. Você precisa instalar CRDs, configurar RBAC, criar bucket e roles, associar e remover políticas, passar a role ao EKS e consultar EC2.
- Combine com a plataforma o acesso HTTPS confiável ao Argo Server e um token de curta duração para revisar o plano no passo 7. O Helm sozinho não configura esse acesso.

### Instale o plugin v0.6.0 {#cli}

Se `kubectl iacstack --help` já funciona com a CLI v0.6.0, vá ao passo 0. No Linux ou WSL x86-64 com Docker, você pode extrair o binário da imagem do runner sem instalar Go. Este caminho alternativo ainda precisa de teste em uma máquina limpa.

```bash
BIN="$HOME/.local/opt/iacstack-v0.6.0"
IMG=ghcr.io/iacstack/iacstack-runner-terraform@sha256:0d536215e831dd7d7ba7b684add5006758009ac250bfd130a8b9785b41d47e6b
mkdir -p "$BIN" &&
CID=$(docker create --platform linux/amd64 "$IMG") &&
docker cp "$CID:/usr/local/bin/iacstack" "$BIN/iacstack" &&
docker rm "$CID" &&
printf '%s\n' '#!/usr/bin/env bash' 'exec iacstack kubectl "$@"' > "$BIN/kubectl-iacstack" &&
chmod +x "$BIN/iacstack" "$BIN/kubectl-iacstack" &&
export PATH="$BIN:$PATH" &&
kubectl plugin list &&
kubectl iacstack --help
```

O `PATH` vale para este terminal. Se aparecer `exec: iacstack: not found`, confira `command -v iacstack` e `command -v kubectl-iacstack`. O plugin chama o binário.

## 0. Confira a conta, o cluster e a VPC

Abra um Bash separado com `bash`. Cole um bloco por vez na mesma sessão. Se usar um profile, selecione-o agora, com `export AWS_PROFILE` e o nome do perfil do sandbox. Se um comando falhar, pare e corrija a causa. A verificação exige o ARN do cluster comercial no kubeconfig.

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
STACK=manual-approval-security-group
NS=platform-system
SA=iacstack-aws-sg
ARGO_NS=argo-workflows
kubectl config current-context
kubectl cluster-info
ARN=$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')
[[ "$ARN" =~ ^arn:aws:eks:([a-z0-9-]+):([0-9]{12}):cluster/([a-zA-Z0-9_-]+)$ ]] || { echo "Expected EKS ARN" >&2; exit 1; }
AWS_REGION=${BASH_REMATCH[1]}
K8S_ACCOUNT_ID=${BASH_REMATCH[2]}
EKS_CLUSTER=${BASH_REMATCH[3]}
export AWS_REGION
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --region "$AWS_REGION" --query Account --output text)
[[ "$AWS_ACCOUNT_ID" == "$K8S_ACCOUNT_ID" ]] || { echo "Check AWS_PROFILE" >&2; exit 1; }
ENDPOINT=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" --output json |
  jq -er --arg url "$ENDPOINT" --arg arn "$ARN" '.cluster | select(.status == "ACTIVE" and .endpoint == $url and .arn == $arn)
    | .resourcesVpcConfig.vpcId | select(test("^vpc-[a-f0-9]+$"))')
printf 'Account %s | Cluster %s | Region %s | VPC %s\n' "$AWS_ACCOUNT_ID" "$EKS_CLUSTER" "$AWS_REGION" "$LAB_VPC_ID"
kubectl iacstack --help
```

Continue somente se a conta e a VPC forem as do laboratório. Anote os nomes e IDs impressos para a limpeza.

## 1. Crie um bucket privado

O Terraform grava o estado e o lock em `states/`. O Argo grava os artefatos em `artifacts/`. Os dois prefixos podem conter dados sensíveis.

```bash
LAB_ID=$(date +%s)
IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$IACSTACK_BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --output json | jq -e '.Status == "Enabled"'
```

## 2. Instale o Argo Workflows

Pule a instalação se já existe um Argo compatível no namespace do lab. Confirme que ele observa esse namespace e aceita autenticação `client`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --create-namespace \
  --set server.secure=true --set 'server.authModes[0]=client' --wait --timeout 5m
```

Confira as APIs antes de configurar o runner.

```bash
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io workflowtaskresults.argoproj.io
```

## 3. Dê ao runner acesso ao Kubernetes e à AWS

### Identidade e artefatos

O único ConfigMap do exemplo informa ao Argo onde armazenar artefatos. Os scripts estão no template e o pod busca o código pelo Git.

```bash
kubectl -n "$ARGO_NS" create serviceaccount "$SA"
kubectl -n "$ARGO_NS" create role iacstack-sg-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io
kubectl -n "$ARGO_NS" create rolebinding iacstack-sg-results \
  --role=iacstack-sg-results --serviceaccount="$ARGO_NS:$SA"
kubectl -n "$ARGO_NS" create configmap iacstack-lab-artifacts \
  --from-literal=s3="$(printf 's3:\n  bucket: %s\n  endpoint: s3.%s.amazonaws.com\n  region: %s\n  useSDKCreds: true\n' \
  "$IACSTACK_BUCKET" "$AWS_REGION" "$AWS_REGION")"
```

### Role do runner para o laboratório descartável

Revise a política de confiança antes de criar a role. Mantenha as tags de sessão do EKS habilitadas para vincular o acesso ao cluster, namespace e conta de serviço selecionados. [Tags de sessão do EKS](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html)

```bash
BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller
LAB="$BASE/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/eks-lab"
curl -fsSL "$LAB/pod-trust.json" |
  jq -e --arg cluster "$EKS_CLUSTER" --arg arn "$ARN" --arg sa "$SA" '
    .Statement[0].Condition.StringEquals = {
      "aws:RequestTag/eks-cluster-arn": $arn,
      "aws:RequestTag/eks-cluster-name": $cluster,
      "aws:RequestTag/kubernetes-namespace": "argo-workflows",
      "aws:RequestTag/kubernetes-service-account": $sa
    }' > trust.json
cat trust.json
```

Crie uma role exclusiva para o runner. Anote o ARN e confira se pertence à conta do passo 0.

```bash
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

**Somente para o quickstart.** As duas políticas da AWS abaixo permitem alterar ou apagar recursos além do grupo e do bucket do laboratório. A política de EC2 inclui também Elastic Load Balancing, CloudWatch e Auto Scaling. Associe ambas exclusivamente à role temporária do runner. Confira se aparecem exatamente essas duas políticas. [AmazonEC2FullAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonEC2FullAccess.html) · [AmazonS3FullAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonS3FullAccess.html)

```bash
EC2_POLICY=arn:aws:iam::aws:policy/AmazonEC2FullAccess
S3_POLICY=arn:aws:iam::aws:policy/AmazonS3FullAccess
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$EC2_POLICY"
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$S3_POLICY"
aws iam list-attached-role-policies --role-name "$ROLE_NAME" --output json |
  jq -e --arg ec2 "$EC2_POLICY" --arg s3 "$S3_POLICY" '
    [.AttachedPolicies[].PolicyArn] | sort | select(. == ([$ec2, $s3] | sort))'
```

### EKS Pod Identity

Associe a role do runner à conta de serviço criada acima. Anote o ID da associação.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s %s\n' "$ROLE_ARN" "$ASSOC_ID" "$IACSTACK_BUCKET"
```

Confira cluster, namespace, conta de serviço e role antes de continuar. Aguarde a propagação. Se a associação já existir, inspecione-a antes de alterar algo.

```bash
aws eks describe-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" --output json |
  jq -e --arg cluster "$EKS_CLUSTER" --arg ns "$ARGO_NS" --arg sa "$SA" --arg role "$ROLE_ARN" '
    .association | select(.clusterName == $cluster and .namespace == $ns
      and .serviceAccount == $sa and .roleArn == $role and .disableSessionTags != true)
    | {clusterName, namespace, serviceAccount, roleArn}'
```

### Leitura do plano pelo Argo Server

O servidor precisa ler `artifacts/aws-sg/*/review.txt` no bucket novo. Se ele já é gerenciado pela plataforma, peça esse acesso à equipe e pule o bloco abaixo. Em uma instalação nova e exclusiva do passo 2, associe uma segunda role ao servidor. Ela permite ler apenas a revisão em texto.

```bash
SERVER_SA=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server \
  -o jsonpath='{.spec.template.spec.serviceAccountName}')
[[ -n "$SERVER_SA" && "$SERVER_SA" != default && "$SERVER_SA" != "$SA" ]] || exit 1
READER_ROLE="iacstack-lab-review-$LAB_ID"
jq --arg sa "$SERVER_SA" \
  '.Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-service-account"] = $sa' \
  trust.json > reader-trust.json
jq -n --arg bucket "arn:aws:s3:::$IACSTACK_BUCKET" \
  '{Version:"2012-10-17",Statement:[
    {Effect:"Allow",Action:"s3:GetObject",Resource:($bucket+"/artifacts/aws-sg/*/review.txt")},
    {Effect:"Allow",Action:"s3:ListBucket",Resource:$bucket,
     Condition:{StringLike:{"s3:prefix":"artifacts/aws-sg/*/review.txt*"}}}
  ]}' > reader.json
READER_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --assume-role-policy-document file://reader-trust.json --query Role.Arn --output text)
aws iam put-role-policy --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --policy-name lab-review --policy-document file://reader.json
READER_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SERVER_SA" \
  --role-arn "$READER_ARN" --query association.associationId --output text)
printf '%s %s\n' "$READER_ARN" "$READER_ID"
aws eks describe-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID" --output json |
  jq -e --arg ns "$ARGO_NS" --arg sa "$SERVER_SA" --arg role "$READER_ARN" '
    .association | select(.namespace == $ns and .serviceAccount == $sa and .roleArn == $role)
    | {namespace, serviceAccount, roleArn}'
kubectl -n "$ARGO_NS" rollout restart deployment/argo-workflows-server
kubectl -n "$ARGO_NS" rollout status deployment/argo-workflows-server --timeout=5m
```

## 4. Instale o controller com o alias manual

`manual-aws-sg` liga a stack ao template do passo 5. Esta instalação cria um catálogo com um alias. Em ambientes compartilhados, mantenha a lista completa de `workflows` no Git, pois o Helm substitui essa lista em um upgrade.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.6.0 --namespace "$NS" --create-namespace --wait --timeout 5m -f - <<'YAML'
controller:
  stackNamespace: platform-system
  watchAllNamespaces: false
defaultWorkflow: manual-aws-sg
workflows:
- name: manual-aws-sg
  namespace: argo-workflows
  templateRef:
    name: iacstack-manual-aws-sg
  serviceAccountName: iacstack-aws-sg
  contract:
    authorization: true
    controllerClaim: true
    reviewDigest: true
  parameters:
    input:
      intent: intent
    output:
      executionBinding: execution-binding
      executionProgress: execution-progress
      approvalRequest: approval-request
      authorizationRequest: authorization-request
      executionResult: execution-result
YAML
```

O runner lê a stack e solicita autorização ao controller por `IaCStackClaim`. A permissão de decidir é do operador.

```bash
kubectl -n "$NS" create -f - <<'YAML'
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: iacstack-sg-claim
rules:
- apiGroups: ["iacstack.io"]
  resources: ["iacstacks"]
  resourceNames: ["manual-approval-security-group"]
  verbs: ["get"]
- apiGroups: ["iacstack.io"]
  resources: ["iacstackclaims"]
  verbs: ["create"]
YAML
kubectl -n "$NS" create rolebinding iacstack-sg-claim \
  --role=iacstack-sg-claim --serviceaccount="$ARGO_NS:$SA"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

## 5. Crie um único WorkflowTemplate

[Inspecione o YAML](https://github.com/iacstack/iac-stack-controller/blob/f55eb6481bfab384a2512693290f2854ee2a652a/website/static/examples/eks-lab/quickstart-manual.yaml). O download usa um commit fixo desta prévia porque a tag v0.6.0 ainda não inclui o arquivo. O pod valida as revisões do módulo e da [configuração Terraform](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/eks-lab/terraform/security-group/main.tf). O plano é texto simples.

```bash
REF=f55eb6481bfab384a2512693290f2854ee2a652a
curl -fsSL "$BASE/$REF/website/static/examples/eks-lab/quickstart-manual.yaml" -o quickstart-manual.yaml
echo 'a60a71d746143dc15cea09bef36bb8bf5a8fdb794f40dc3149bf9085dbd4cea2  quickstart-manual.yaml' | sha256sum -c -
sed "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g; s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g; s/LAB_REGION/$AWS_REGION/g; s/LAB_VPC_ID/$LAB_VPC_ID/g" \
  quickstart-manual.yaml > workflow.yaml
kubectl create --dry-run=server -f workflow.yaml
kubectl create -f workflow.yaml
```

## 6. Crie a stack e acompanhe o plano

Confirme que o nome está livre na VPC. Espere `[]`. Se já houver um grupo, pare.

```bash
lab_security_group() {
  aws ec2 describe-security-groups --region "$AWS_REGION" \
    --filters "Name=vpc-id,Values=$LAB_VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
    --query 'SecurityGroups[].{ID:GroupId,VPC:VpcId,Name:GroupName,Tags:Tags}' --output json
}
lab_security_group | jq -e 'select(length == 0)'
```

Este é o pedido que inicia a execução. `Retain` preserva o recurso se alguém apagar a stack.

```bash
kubectl create -f - <<YAML
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: manual-approval-security-group
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/terraform-aws-modules/terraform-aws-security-group.git
    path: examples/complete
    version: v4.13.0
  workflowRef:
    name: manual-aws-sg
  inputs:
    vpc_id: "$LAB_VPC_ID"
  lifecycle:
    deletionPolicy: Retain
YAML
set +e
kubectl iacstack list -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
```

Repita `status` até aparecer o Workflow. Os steps e os logs só ficam disponíveis quando o Argo cria os respectivos nós e pods.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack artifacts "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Validate
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Plan
```

Na primeira execução, procure `1 to add, 0 to change, 0 to destroy` e aguarde `Waiting`. O grupo ainda deve estar ausente. Em uma execução posterior com `NoChanges` o fluxo termina sem pedir aprovação.

## 7. Leia o plano que será aprovado

Informe a URL HTTPS confiável do Argo Server e o token da sua identidade sem o prefixo `Bearer`. Para uma CA privada, exporte `CURL_CA_BUNDLE` com o caminho do certificado da CA. A CLI consulta a API do Argo e verifica o conteúdo do artefato.

```bash
read -rp 'Argo Server (https://...): ' IACSTACK_ARGO_URL
read -rsp 'Argo token: ' IACSTACK_ARGO_TOKEN
printf '\n'
export IACSTACK_ARGO_URL IACSTACK_ARGO_TOKEN
```

O bloco abaixo guarda o ID somente se a execução e o plano continuarem os mesmos após a leitura. Se não aparecer `PLAN_ID`, pare e confira `status`.

```bash
pending_review() {
  kubectl get iacstack "$STACK" -n "$NS" -o json |
    jq -er '.status | select(.capabilities.managedApproval == true)
      | .execution.approval | select(.pending == true)
      | [.workflowUID, .planID, .preview.sha256]
      | select(all(.[]; type == "string" and length > 0)) | @tsv'
}
unset PLAN_ID
REVIEW=$(pending_review) &&
  kubectl iacstack plan "$STACK" -n "$NS" &&
  test "$REVIEW" = "$(pending_review)" &&
  PLAN_ID=$(cut -f2 <<< "$REVIEW") &&
  printf 'PLAN_ID=%s\n' "$PLAN_ID"
```

Confira a conta, a VPC, o nome `iacstack-lab-manual-sg`, as tags e todas as ações propostas. Os logs servem para diagnóstico. Use o plano verificado para decidir.

## 8. Aprove ou rejeite

Escolha **um** comando dentro de uma hora. Se o ID ou a execução mudou, volte ao passo 7.

**Aprovar** autoriza a tentativa de aplicar o plano revisado.

```bash
test -n "${REVIEW:-}" && test "$REVIEW" = "$(pending_review)" &&
  kubectl iacstack approve "$STACK" -n "$NS" --plan-id "${PLAN_ID:?Review step 7}"
```

**Rejeitar** encerra a tentativa sem aplicar a mudança. Confira o status e confirme que o grupo continua ausente se rejeitou a criação.

```bash
test -n "${REVIEW:-}" && test "$REVIEW" = "$(pending_review)" &&
  kubectl iacstack reject "$STACK" -n "$NS" --plan-id "${PLAN_ID:?Review step 7}"
```

Após a rejeição, espere `ApprovalRejected` e uma lista vazia se rejeitou a criação. Pule os logs de apply e siga ao passo 10 quando a execução terminar.

```bash
kubectl iacstack status "$STACK" -n "$NS"
lab_security_group
```

## 9. Confira o resultado na AWS

Após aprovar, acompanhe até `Succeeded` com resultado `Verified`. Confirme um único grupo na VPC esperada e anote o ID.

```bash
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Apply
lab_security_group
```

## 10. Remova o que o laboratório criou {#cleanup}

**Se criou o grupo**, confirme o ID, a conta e a VPC. Solicite a destruição explícita. Apagar a stack com `Retain` deixaria o grupo na AWS. Se rejeitou a criação e o grupo está ausente, pule a solicitação de destruição.

```bash
unset PLAN_ID REVIEW
kubectl patch iacstack "$STACK" -n "$NS" --type merge \
  -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Aguarde a **nova** execução em `Waiting`. Repita os passos 7 e 8 com o novo ID. Aprove somente se o plano remover apenas o grupo deste laboratório. Aguarde a conclusão e confirme `[]`. Em caso de falha ou resultado incerto, preserve a stack, o bucket e as permissões para investigar.

```bash
kubectl iacstack status "$STACK" -n "$NS"
lab_security_group
```

Com a execução encerrada e o grupo ausente, limpe os recursos exclusivos deste lab. Se o controller já removeu a stack, o primeiro comando de exclusão pode não encontrar nada.

```bash
(
  set -eo pipefail
  test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
  test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
  test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
  lab_security_group | jq -e 'select(length == 0)'
  kubectl delete iacstack "$STACK" -n "$NS" --ignore-not-found
  kubectl delete -f workflow.yaml
  kubectl -n "$NS" delete rolebinding,role iacstack-sg-claim
  kubectl -n "$ARGO_NS" delete rolebinding,role iacstack-sg-results
  kubectl -n "$ARGO_NS" delete configmap iacstack-lab-artifacts
  aws eks delete-pod-identity-association --region "$AWS_REGION" \
    --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
  kubectl -n "$ARGO_NS" delete serviceaccount "$SA"
  aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn "$EC2_POLICY"
  aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn "$S3_POLICY"
  aws iam list-attached-role-policies --role-name "$ROLE_NAME" --output json |
    jq -e '.AttachedPolicies | length == 0'
  aws iam delete-role --region "$AWS_REGION" --role-name "$ROLE_NAME"
)
unset IACSTACK_ARGO_TOKEN
```

A contagem de políticas deve chegar a zero antes de excluir a role. Se a instalação parou antes de criar a stack, remova apenas as associações e os recursos que registrou, incluindo as duas políticas associadas.

Se criou a role de leitura no passo 3, remova-a. Para um Argo compartilhado, peça à plataforma que revogue o acesso ao bucket.

```bash
(
  set -eo pipefail
  test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
  test "$(aws iam get-role --role-name "${READER_ROLE:?}" --query Role.Arn --output text)" = "${READER_ARN:?}"
  aws eks delete-pod-identity-association --region "$AWS_REGION" \
    --cluster-name "$EKS_CLUSTER" --association-id "${READER_ID:?}"
  aws iam delete-role-policy --region "$AWS_REGION" --role-name "${READER_ROLE:?}" --policy-name lab-review
  aws iam delete-role --region "$AWS_REGION" --role-name "$READER_ROLE"
)
```

O bucket versionado continua gerando custos. Após o prazo de retenção, remova as versões, marcadores de exclusão e o bucket conforme a política da conta. Desinstale **apenas** as releases que você criou para esse lab.

```bash
helm uninstall iacstack-controller -n "$NS"
```

Se instalou o Argo no passo 2 e nenhum outro fluxo o utiliza, remova-o também.

```bash
helm uninstall argo-workflows -n "$ARGO_NS"
```

## Privilégio mínimo para produção {#least-privilege}

Para uma avaliação separada, gere uma política mais restrita a partir do modelo da v0.6.0. Este exemplo usa as variáveis dos passos 0 a 3 e grava um arquivo local. Ainda requer validação em EKS. Manter FullAccess associado invalidaria o teste de privilégio mínimo.

```bash
curl -fsSL "$LAB/sg-permissions.json" |
  sed "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g; s/LAB_REGION/$AWS_REGION/g; s/LAB_VPC_ID/$LAB_VPC_ID/g; s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" |
  jq -e '.Statement |= map(
    if .Action == "s3:ListBucket" then
      .Condition.StringLike["s3:prefix"] = ["env:/*","states/manual-approval-security-group/*","artifacts/aws-sg/*"]
    elif .Action == "s3:DeleteObject" then
      .Resource |= map(select(endswith("/manual-approval-security-group/terraform.tfstate.tflock")))
    elif (.Resource | type) == "array" then
      .Resource |= map(select(contains("direct-apply") | not))
    else . end)' > runner.json
cat runner.json
```

Teste com uma role restrita e separada. Valide a chave de state, contenção e liberação do lock, gravação e leitura de artefatos, tags de EC2 e limpeza. Confirme negativas fora dos caminhos, da VPC e das tags previstas. Revise a reutilização de tags em outros grupos e restrinja eventual acesso ao KMS à chave necessária. [Boas práticas do IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)

## Se algo falhar

| Sintoma | O que conferir |
|---|---|
| `ExecutionFailed` | Use `steps` e `logs --step` do passo 6 na execução que falhou. Confira o primeiro erro do pod. |
| `AccessDenied` | Identifique a ação, a role e a chave. Confira `terraform.tfstate`, `terraform.tfstate.tflock` com `use_lockfile=true`, artefatos e tags do grupo separadamente. |
| `plan` retorna 401, 403 ou erro TLS | Confira validade do token, RBAC, certificado e acesso do servidor a `review.txt`. |
| `managedApproval: false` ou `approval gate does not match the recorded Workflow` | Confirme o alias do passo 4 e o template do passo 5. Pare se a execução usa o gate legado. Não altere o nó do Argo manualmente. |

## Outros cenários {#como-ler-os-arquivos-do-lab}

Os guias de [aprovação nativa]({{< relref "/docs/eks-labs/manual-approval" >}}), [apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) e [OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) usam outra preparação. Para reproduzi-los em um ambiente separado, siga o [guia anterior](https://github.com/iacstack/iac-stack-controller/blob/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31/website/content/docs/eks-labs/_index.pt-br.md). No passo 2 daquele guia, substitua a diretiva `lab-assets` pela extração de `website/static/examples/eks-lab` do [arquivo da mesma revisão](https://github.com/iacstack/iac-stack-controller/archive/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31.zip).

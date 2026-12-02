---
title: Quickstart no EKS
weight: 15
---

Você vai criar um Security Group com Terraform e acompanhar a execução no Argo. Uma **IaCStack** é o pedido que você envia ao Kubernetes. O **controller** lê esse pedido, encontra o workflow escolhido e acompanha a tentativa. O **Argo** executa as etapas. O **runner** é o pod em que o Terraform planeja e aplica a mudança na AWS.

[1. Apply direto de Security Group]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

Cada cenário depende apenas da preparação desta página. Faça os três na ordem para comparar os fluxos ou vá direto ao cenário que quer testar. A imagem de runner e a versão do controller são as mesmas; muda a receita selecionada pela stack.

## Como ler os arquivos do laboratório

Abra a pasta `website/static/examples/eks-lab/` no repositório. Siga uma solicitação de SG por estes arquivos, na ordem em que as peças se conectam.

| Abra | Procure | O que isso explica |
|---|---|---|
| [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/direct-stack.yaml) | `spec.workflowRef.name` | A stack pede o alias `direct-aws-sg` e passa `vpc_id` ao módulo. Para testar a aprovação, `manual-stack.yaml` escolhe o alias `manual-aws-sg`. |
| [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml) | `workflows[].templateRef.name` | O registro do alias aponta para iacstack-direct-aws-sg no namespace argo-workflows e escolhe a ServiceAccount do executor. |
| [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/sg-workflow.yaml) | `entrypoint: pipeline` | O arquivo registra dois WorkflowTemplates independentes: direto e manual. O template interno chamado pipeline lista os passos e suas condições. A implementação de cada passo está no mesmo arquivo, em spec.templates. |
| [shared.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/shared.yaml) | `report.jq` | O filtro gera o Plan Review nos três cenários e o HTML da decisão apenas no cenário com OPA. |

Ao enviar uma IaCStack, o controller cria um **Workflow** para aquela tentativa. É esse objeto que você abre no Argo. Para entender por que um nó apareceu ou foi pulado, volte ao **WorkflowTemplate** e procure seu nome em `pipeline.steps`. Para encontrar a tentativa atual a partir da stack, leia `status.execution.workflow`.

> Se você já executou uma versão anterior com o alias `governed-aws-sg`, encerre aquelas stacks com os manifests da versão anterior antes de substituir os aliases. O roteiro abaixo parte de um lab novo.

## 1. Prepare um cluster de laboratório

Use uma conta sandbox em us-east-1, uma sessão AWS autorizada, AWS CLI v2, kubectl, Helm, Git, jq e Bash. Os exemplos criam recursos reais e o EKS gera custos. Para criar um cluster descartável do zero com eksctl, use:

```bash
export AWS_REGION=us-east-1 CLUSTER=iacstack-lab
aws sts get-caller-identity
# Optional: create a new sandbox cluster
eksctl create cluster --name "$CLUSTER" --region "$AWS_REGION" --managed --nodes 1 --node-type m5.large
aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION"
kubectl get nodes
```

Use o nome do cluster existente se você já tem um. Mantenha o contexto desse EKS durante os três exercícios.

Em um EKS dedicado com nodes Linux/amd64, siga [Integração com Amazon EKS]({{< relref "/docs/getting-started/eks" >}}) e conclua [Instalação com Helm]({{< relref "/docs/getting-started/helm" >}}) até o primeiro workflow concluir. Isso instala os CRDs, controller, Argo, namespace e a Role de resultados.

## 2. Prepare state e renderize os arquivos

Copie os arquivos para um diretório de trabalho. Escolha um bucket privado e exclusivo do lab, com versionamento, criptografia e bloqueio de acesso público. O mesmo bucket usa states/ para o state e lock e artifacts/ para o workspace privado e HTML. Crie-o se ainda não existir.

A revisão padrão fixa os manifests usados neste guia com controller e runner na versão `0.1.0-alpha.2`. Para testar um PR antes do merge, defina `LAB_EXAMPLES_REF` com a branch dele. Comece em um diretório novo e pare se o checkout falhar.

```bash
git clone --no-checkout https://github.com/iacstack/iac-stack-controller.git
LAB_EXAMPLES_REF=${LAB_EXAMPLES_REF:-1729f6a599716be7c7cdb3b60d032745f420677d}
git -C iac-stack-controller fetch origin "$LAB_EXAMPLES_REF" &&
  git -C iac-stack-controller checkout --detach FETCH_HEAD
cp -R iac-stack-controller/website/static/examples/eks-lab ./eks-lab
cd eks-lab
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
BUCKET="iacstack-lab-state-$ACCOUNT-us-east-1"
# New bucket only
aws s3api create-bucket --bucket "$BUCKET" --region us-east-1
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api get-bucket-encryption --bucket "$BUCKET"
mkdir -p rendered
for f in *.yaml *-permissions.json; do
  sed -e "s/LAB_ACCOUNT_ID/$ACCOUNT/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" \
      -e "s/LAB_VPC_ID/$VPC/g" "$f" > "rendered/$f"
done
```

## 3. Conecte as identidades

Instale o EKS Pod Identity Agent se ele ainda não estiver presente. As duas contas de serviço executoras acessam os recursos previstos nos respectivos exercícios. A conta do Argo Server precisa ler apenas os HTMLs e listar os prefixos de review. O leitor humano usa o RBAC do namespace. Revise os arquivos de permissões com o administrador da sandbox. O SG foi criado no ensaio original com permissão temporariamente ampliada; a policy restrita distribuída aqui precisa de aceite na sua conta.

```bash
aws eks list-addons --cluster-name "$CLUSTER"
# If missing:
aws eks create-addon --cluster-name "$CLUSTER" --addon-name eks-pod-identity-agent
aws eks wait addon-active --cluster-name "$CLUSTER" --addon-name eks-pod-identity-agent
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
SERVER_SA=$(kubectl -n argo-workflows get deploy argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}')
for pair in "sg iacstack-aws-sg" "opa iacstack-opa-aws" "reader $SERVER_SA"; do
  read -r purpose sa <<< "$pair"
  role="iacstack-lab-$purpose"
  sed -e "s/LAB_CLUSTER_NAME/$CLUSTER/g" -e "s/LAB_SERVICE_ACCOUNT/$sa/g" pod-trust.json > "rendered/$purpose-trust.json"
  aws iam create-role --role-name "$role" --assume-role-policy-document "file://rendered/$purpose-trust.json" || break
  aws iam put-role-policy --role-name "$role" --policy-name lab --policy-document "file://rendered/$purpose-permissions.json" || break
  aws eks create-pod-identity-association --cluster-name "$CLUSTER" --namespace argo-workflows \
    --service-account "$sa" --role-arn "arn:aws:iam::$ACCOUNT:role/$role" || break
done
aws eks list-pod-identity-associations --cluster-name "$CLUSTER"
kubectl -n argo-workflows rollout restart deployment/argo-workflows-server
kubectl -n argo-workflows rollout status deployment/argo-workflows-server
```

Os comandos de criação pressupõem roles dedicadas novas. Se a conta já tiver roles ou associações, confira trust, policy, namespace e ServiceAccount das três antes de continuar. Aguarde a propagação da associação antes de reiniciar o Argo Server.

## 4. Instale as receitas de execução

O arquivo controller-values.yaml liga cada alias a um WorkflowTemplate e a uma ServiceAccount. O arquivo `sg-workflow.yaml` contém a raiz Terraform do SG e as pipelines direta e manual. opa-workflow.yaml contém as raízes S3/VPC e a política Rego. shared.yaml fornece o repositório S3 e o gerador HTML. Os values a seguir pertencem ao cluster dedicado e substituem a lista de aliases. Confira os templates antes de criar a primeira stack.

```bash
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl apply -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
helm upgrade iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 -n platform-system -f rendered/controller-values.yaml --wait
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
kubectl auth can-i patch iacstacks.iacstack.io/direct-apply-security-group --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-aws-sg -n platform-system
```

## 5. Abra a interface

[Abrir o Argo Workflows]({{< relref "/docs/operations/argo-ui" >}}). Na sandbox com o chart Argo 2.0.18 use autenticação client, TLS e o revisor do laboratório. O token de curta duração identifica a ServiceAccount compartilhada. Guarde-o apenas na sessão local.

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Abra https://localhost:2746, entre com o token e selecione o namespace argo-workflows. Deixe o port-forward aberto em outro terminal. Agora siga para [1. Apply direto de Security Group]({{< relref "/docs/eks-labs/direct-apply" >}}).

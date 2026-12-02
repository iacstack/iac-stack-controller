---
title: Quickstart no EKS
linkTitle: Labs no EKS
description: Prepare um EKS isolado e execute três cenários de Terraform na AWS.
weight: 12
aliases: ["/docs/getting-started/eks/"]
---

Use um EKS que você já tem para testar Terraform na AWS. Comece pelo Security Group direto, depois veja o que muda com aprovação e OPA. Cada cenário roda sozinho.

[1. Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

## 1. Confira os pré-requisitos

- **EKS de sandbox já rodando**, com nós Linux/amd64. [Criação do cluster na AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html).
- **Bucket S3 privado**, na região do cluster, para state e artefatos do lab. [Criação do bucket na AWS](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html).
- **EKS Pod Identity** disponível no cluster. Você associa as funções dos pods no passo 3. [Configurar Pod Identity na AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html).

Use Bash, curl, AWS CLI, kubectl, Helm e jq. Os labs criam recursos reais que podem gerar custos. Use só uma conta de sandbox e mantenha o state até terminar a [limpeza]({{< relref "/docs/eks-labs/cleanup" >}}).

## 2. Use seu cluster e baixe os exemplos

Troque o nome do cluster e do bucket. O comando usa a região da sua sessão AWS; se ela não estiver configurada, defina `AWS_REGION` com a região do cluster. Confira a conta, o contexto e a VPC antes de continuar. Use o mesmo terminal até terminar o lab.

```bash
AWS_REGION=${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}
: "${AWS_REGION:?Set AWS_REGION to the region of your EKS cluster}"
CLUSTER=your-existing-sandbox-cluster
BUCKET=your-existing-private-lab-bucket

aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION" || exit 1
kubectl config current-context
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --region "$AWS_REGION" \
  --query cluster.resourcesVpcConfig.vpcId --output text)
printf 'Account: %s\nRegion: %s\nVPC: %s\nBucket: %s\n' "$ACCOUNT" "$AWS_REGION" "$VPC" "$BUCKET"
```

Em um diretório vazio, baixe os exemplos e preencha a configuração do lab:

```bash
{{< lab-assets "eks-lab" >}}
cd eks-lab
bash render.sh "$AWS_REGION" "$ACCOUNT" "$VPC" "$BUCKET" || exit 1
```

## 3. Prepare o Argo e o acesso dos pods

Se o Argo Workflows já monitora `argo-workflows`, pule a instalação:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Instale as contas de serviço e as permissões Kubernetes dos exemplos:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
```

No namespace `argo-workflows`, [associe no EKS](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) uma role por identidade necessária. Use os JSONs de exemplo em `rendered/` como ponto de partida. Em `pod-trust.json`, preencha o nome do cluster e da ServiceAccount. O controller não precisa de role da AWS.

| Lab | ServiceAccount | Política de exemplo |
| --- | --- | --- |
| Direto e manual | `iacstack-aws-sg` | `sg-permissions.json` |
| OPA | `iacstack-opa-aws` | `opa-permissions.json` |
| Para ler HTML no manual e no OPA | A ServiceAccount do servidor Argo | `reader-permissions.json` |

Para o leitor de HTML, confira o nome da ServiceAccount do servidor com `kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath="{.spec.template.spec.serviceAccountName}"`.

## 4. Instale o controller e os workflows

Use uma instalação dedicada: os values registram os aliases dos labs e substituem a lista de aliases existente.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 --namespace platform-system --create-namespace \
  --values rendered/controller-values.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl apply --dry-run=server -k rendered &&
  kubectl apply -k rendered
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
```

## 5. Abra o Argo

Se você já tem acesso à interface, use-o. Para um Argo dedicado ao lab, configure o acesso por token e TLS:

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Entre em [https://localhost:2746](https://localhost:2746) com o token temporário e escolha `argo-workflows`. Para manual ou OPA, se a role do leitor acabou de ser associada a um servidor em execução, reinicie o deployment do Argo Server antes de abrir os relatórios.

[1. Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

## Como ler os arquivos do lab

Comece com [`direct-stack.yaml`]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}) (o pedido) e [`workflows/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}) (a ordem Validate → Plan → Apply). O YAML de [cada etapa]({{< site-asset "examples/eks-lab/workflows/steps/direct.yaml" >}}) chama o [script]({{< site-asset "examples/eks-lab/scripts/security-group/plan.sh" >}}) que o Kustomize monta no pod via ConfigMap. O Plan usa o log nativo.

No manual, entra o [HTML do Plan Review]({{< site-asset "examples/eks-lab/reports/plan-review.html" >}}) e a pausa. No terceiro, entra a [política Rego]({{< site-asset "examples/eks-lab/policies/policy.rego" >}}) e um segundo HTML para a decisão. São escolhas do exemplo, separadas do [contrato do controller]({{< relref "/docs/reference/execution-contract" >}}).

[Personalize o Argo]({{< relref "/docs/argo-customization" >}}) · [Diagnostique uma falha]({{< relref "/docs/operations/troubleshooting" >}}) · [Limpe o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

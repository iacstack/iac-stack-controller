---
title: Quickstart no EKS
linkTitle: Labs no EKS
description: Prepare um EKS isolado e execute três cenários de Terraform na AWS.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

[Todos os laboratórios]({{< relref "/docs/labs" >}})

## O que você vai testar

Use um EKS que você já tem para testar Terraform na AWS. Comece pelo Security Group direto, depois veja o que muda com aprovação e OPA. Cada cenário roda sozinho. Se for sua primeira execução, escolha o apply direto e [remova o recurso]({{< relref "/docs/eks-labs/cleanup" >}}) ao terminar.

[1. Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

## 1. Confira os pré-requisitos

- **EKS de sandbox já rodando**, com nós Linux/amd64. [Criação do cluster na AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html).
- **Bucket S3 privado** para state e artefatos do lab. [Como criar o bucket](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html) · [Como o Terraform usa o S3 para state e lock](https://developer.hashicorp.com/terraform/language/backend/s3).
- **EKS Pod Identity** disponível no cluster. Você associa as funções dos pods no passo 3. [Configurar Pod Identity na AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html).

Use Git, Bash, curl, AWS CLI, kubectl, Helm e jq. Os labs criam recursos reais que podem gerar custos. Use só uma conta de sandbox e mantenha o state até terminar a [limpeza]({{< relref "/docs/eks-labs/cleanup" >}}).

## 2. Baixe e prepare os exemplos

Selecione no kubectl o contexto do seu EKS criado pela AWS e use a sessão AWS da conta sandbox. Em um diretório vazio, baixe os exemplos, informe o nome do cluster e o bucket que você já criou:

```bash
{{< lab-assets "eks-lab" >}}
cd eks-lab
bash prepare.sh YOUR_CLUSTER_NAME YOUR_BUCKET_NAME || exit 1
```

O script confirma o contexto com a AWS e gera `rendered/`. Confira o contexto, a conta, a VPC e o bucket que ele mostra antes de continuar. Rode os comandos dos labs no diretório `eks-lab`.

## 3. Prepare o Argo e o acesso dos pods

Se o Argo Workflows já monitora `argo-workflows`, pule a instalação:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Instale as contas de serviço e as permissões Kubernetes dos exemplos. O [RBAC do Argo](https://argo-workflows.readthedocs.io/en/release-3.7/workflow-rbac/) permite que os Pods publiquem resultados; a role IAM abaixo é separada e dá acesso à AWS:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
```

Crie as roles IAM na conta sandbox e use [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) para associar cada role à ServiceAccount abaixo, no namespace `argo-workflows`. Use as políticas renderizadas como exemplos e preencha a relação de confiança em [`pod-trust.json`]({{< site-asset "examples/eks-lab/pod-trust.json" >}}).

O alias em [`controller-values.yaml`]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) liga o pedido da stack ao WorkflowTemplate (`templateRef.name`) e à ServiceAccount (`serviceAccountName`). O Argo usa essa conta no pod do runner, que recebe as permissões da role IAM. O controller não usa essas permissões. Veja [quem faz o quê na arquitetura]({{< relref "/docs/architecture" >}}).

| Lab | ServiceAccount | Política de exemplo |
| --- | --- | --- |
| Direto e manual | `iacstack-aws-sg` | `sg-permissions.json` |
| OPA | `iacstack-opa-aws` | `opa-permissions.json` |
| Para ler HTML no manual e no OPA | A ServiceAccount do servidor Argo | `reader-permissions.json` |

Para o leitor de HTML, confira o nome da ServiceAccount do servidor com `kubectl -n argo-workflows get deployment argo-workflows-server -o jsonpath="{.spec.template.spec.serviceAccountName}"`.

## 4. Instale o controller e os workflows

Use uma instalação dedicada: os values registram os aliases dos labs e substituem a lista existente. Para outro cluster ou upgrade, consulte a [instalação Helm]({{< relref "/docs/getting-started/helm" >}}) e o [ciclo de vida do chart]({{< relref "/docs/operations/helm-lifecycle" >}}).

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.1 --namespace platform-system --create-namespace \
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
  --version 2.0.20 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Entre em [https://localhost:2746](https://localhost:2746) com o token temporário e escolha `argo-workflows`. Para manual ou OPA, se a role do leitor acabou de ser associada a um servidor em execução, reinicie o deployment do Argo Server antes de abrir os relatórios.

[1. Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

## Onde editar {#como-ler-os-arquivos-do-lab}

- **Pedido e entradas:** [`direct-stack.yaml`]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}), em `spec.inputs` e `spec.workflowRef.name`. Veja os campos na [referência da API]({{< relref "/docs/reference/iacstack-api" >}}).
- **Alias, identidade e outputs:** [`controller-values.yaml`]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}). Preserve o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) ao editar os outputs.
- **Workflow e etapas:** [`workflows/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}) define a sequência; [`workflows/steps/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/steps/direct.yaml" >}}) define a imagem do runner e chama [o script de plan]({{< site-asset "examples/eks-lab/scripts/security-group/plan.sh" >}}). Consulte o [guia de WorkflowTemplates do Argo](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/) para criar os seus.

O lab manual acrescenta a pausa e o [HTML de revisão]({{< site-asset "examples/eks-lab/reports/plan-review.html" >}}). No lab OPA, a [política Rego]({{< site-asset "examples/eks-lab/policies/policy.rego" >}}) decide o que fazer. Veja [como funciona]({{< relref "/docs/how-it-works" >}}) para entender como essas peças se conectam.

[Personalize o Argo]({{< relref "/docs/argo-customization" >}}) · [Diagnostique uma falha]({{< relref "/docs/operations/troubleshooting" >}}) · [Limpe o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

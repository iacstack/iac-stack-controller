---
title: Quickstart no EKS
linkTitle: Labs no EKS
description: Crie e confira seu primeiro Security Group com Terraform no EKS.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

[Todos os laboratórios]({{< relref "/docs/labs" >}})

## Orientação de versão e aprovação

O objetivo recomendado de aprendizado é revisar manualmente antes do apply. Os comandos desta página são exemplos legados v0.4.0 preservados, não um quickstart manual v0.6.0 homologado. Um exercício separado no EKS v0.6.0 verificou provisionamento e consulta pela CLI, mas usou gate legado e exigiu correções. Não misture versões de controller e runner nem use IAM amplo para contornar falhas. Antes de começar, desative o pager da AWS CLI (`export AWS_PAGER=""`), confira a conta AWS contra o contexto EKS e informe explicitamente a região desejada. Veja [aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) e [requisitos de identidade]({{< relref "/docs/operations/rbac-identity" >}}).

## Jornada Manual-first desejada

O fluxo abaixo é o contrato do quickstart simplificado. **Ainda não é uma receita executável da v0.6.0**: o template único e a instalação distribuída da CLI precisam ser entregues e homologados. O procedimento de compatibilidade logo abaixo continua disponível, com gate nativo e arquivos legados.

| Passo | O que você faz | Resultado esperado |
| --- | --- | --- |
| 0 | Confere contexto, região, conta AWS e VPC | Nenhum recurso criado; divergência impede prosseguir. |
| 1 | Prepara bucket privado para state, lockfile e artifacts | Backend e repositório de artifacts disponíveis. |
| 2 | Instala ou reutiliza Argo Workflows | Controller do Argo pronto. |
| 3 | Configura ServiceAccount, RBAC e Pod Identity com IAM mínimo | Identidade comprovada e acesso restrito. |
| 4 | Instala o chart com o alias Manual e versões alinhadas | Controller pronto, alias registrado. |
| 5 | Aplica um WorkflowTemplate versionado | Sem checkout local, scripts preparatórios ou relatório HTML obrigatório. |
| 6 | Aplica a IaCStack | Validate → Plan → espera de aprovação. |
| 7 | Revisa o plan e decide pela CLI oficial | Aprovação gerenciada vinculada ao plan; rejeição impede apply. |
| 8 | Confere resultado e depois limpa o sandbox | Security Group verificado; teardown governado. |

[CLI do operador]({{< relref "/docs/reference/operator-cli" >}}) · [Critérios de aceite](https://github.com/iacstack/iac-stack-controller/blob/main/docs/documentation-acceptance.md).

## Procedimento existente (compatibilidade v0.4.0)

## O que você vai testar

Em um EKS de sandbox já disponível, crie um Security Group sem regras de entrada. Para o exercício Manual legado, você precisa acessar o gate do Argo. Direct é uma alternativa que não exige esse gate.

Este guia usa chart e runner v0.4.0. Essa versão não foi requalificada no EKS.

## 0. Confirme a conta e o contexto

Use Bash no terminal do lab e selecione o profile AWS autorizado antes de rodar este bloco. Ele só realiza leituras; usa a entrada ARN canônica do kubeconfig EKS. Se houver divergência, o bloco interrompe o shell; selecione o contexto/profile correto antes de prosseguir. Anote os valores encontrados para o preparo legado.

```bash
export AWS_PAGER=""
EKS_ARN=$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')
if [[ "$EKS_ARN" =~ ^arn:[^:]+:eks:([^:]+):([0-9]{12}):cluster/(.+)$ ]]; then
  export AWS_REGION="${BASH_REMATCH[1]}"
  export K8S_ACCOUNT_ID="${BASH_REMATCH[2]}"
  export EKS_CLUSTER="${BASH_REMATCH[3]}"
else
  printf 'Selecione o contexto EKS canônico antes de continuar.\n' >&2
  exit 1
fi
export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --region "$AWS_REGION" --query Account --output text)"
test "$AWS_ACCOUNT_ID" = "$K8S_ACCOUNT_ID" || {
  printf 'A conta da AWS CLI não corresponde à do EKS. Pare.\n' >&2
  exit 1
}
CLUSTER_JSON="$(aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" --output json)" || exit 1
test "$(jq -r '.cluster.arn' <<< "$CLUSTER_JSON")" = "$EKS_ARN" || exit 1
test "$(jq -r '.cluster.endpoint' <<< "$CLUSTER_JSON")" = "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" || exit 1
export LAB_VPC_ID="$(jq -er '.cluster.resourcesVpcConfig.vpcId | strings | select(length > 0)' <<< "$CLUSTER_JSON")" || exit 1
printf 'Cluster: %s | Region: %s | VPC: %s | Account: %s\n' "$EKS_CLUSTER" "$AWS_REGION" "$LAB_VPC_ID" "$AWS_ACCOUNT_ID"
```

## 1. Confira os pré-requisitos

- **EKS de sandbox já rodando**, com nós Linux/amd64. [Criação do cluster na AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html).
- **Bucket S3 privado** para state e artefatos do lab. [Criação do bucket na AWS](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html).
- **EKS Pod Identity** disponível no cluster. Você associa as funções dos pods no passo 3. [Configurar Pod Identity na AWS](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html).

Use Bash, Git, curl, AWS CLI, kubectl, Helm e jq. Os labs criam recursos reais que podem gerar custos. Use só uma conta de sandbox e mantenha o state até terminar a [limpeza]({{< relref "/docs/eks-labs/cleanup" >}}).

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

No cenário direto, reutilize uma role autorizada ou crie uma com `rendered/sg-permissions.json` e a [trust policy]({{< site-asset "examples/eks-lab/pod-trust.json" >}}). Ela precisa acessar o state, o lock e os artefatos do lab no S3 e criar/remover o Security Group na VPC do lab. Associe a role à ServiceAccount `iacstack-aws-sg` em `argo-workflows` via Pod Identity. A identidade AWS é do runner, não do controller.

Se for criar a role, substitua `LAB_CLUSTER_NAME` pelo nome do cluster e `LAB_SERVICE_ACCOUNT` por `iacstack-aws-sg` na trust policy antes de salvá-la. Use `rendered/sg-permissions.json` como política de permissões da role.

```bash
bash lab-aws.sh eks create-pod-identity-association \
  --cluster-name YOUR_CLUSTER_NAME --namespace argo-workflows \
  --service-account iacstack-aws-sg --role-arn YOUR_ROLE_ARN
```

Se a associação já existe com a role correta, pule esse comando.

## 4. Instale o controller e os workflows

Use uma instalação dedicada: os values registram os aliases dos labs e substituem a lista de aliases existente.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.4.0 --namespace platform-system --create-namespace \
  --values rendered/controller-values.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl apply --dry-run=server -k rendered &&
  kubectl apply -k rendered
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
```

## 5. Prepare o acesso à aprovação para o exercício Manual

Direct não é pré-requisito. Para o exercício Manual existente, configure o leitor de relatórios e o acesso ao gate nativo do Argo. Para Direct, pule este passo. Para OPA, configure também a identidade adicional.

Para OPA, associe `opa-permissions.json` à role de `iacstack-opa-aws`. Para ler HTML, associe uma role com `reader-permissions.json` à ServiceAccount do Argo Server.

Se você já tem acesso à interface, use-o. Para um Argo dedicado ao lab, configure o acesso por token e TLS:

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.20 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Entre em [https://localhost:2746](https://localhost:2746) com o token temporário e escolha `argo-workflows`. Para manual ou OPA, se a role do leitor acabou de ser associada a um servidor em execução, reinicie o deployment do Argo Server antes de abrir os relatórios.

## 6. Escolha e execute o cenário

- **Recomendado:** [Aprovação manual (gate Argo legado)]({{< relref "/docs/eks-labs/manual-approval" >}}).
- Alternativa: [Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}).
- Avançado: [Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}).

## Onde editar {#como-ler-os-arquivos-do-lab}

- **Pedido e entradas:** [`direct-stack.yaml`]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}), em `spec.inputs` e `spec.workflowRef.name`.
- **Alias, identidade e outputs:** [`controller-values.yaml`]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}). Preserve o [contrato de execução]({{< relref "/docs/reference/execution-contract" >}}) ao editar os outputs.
- **Workflow e etapas:** [`workflows/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}) define a sequência; [`workflows/steps/direct.yaml`]({{< site-asset "examples/eks-lab/workflows/steps/direct.yaml" >}}) define a imagem do runner e chama [o script de plan]({{< site-asset "examples/eks-lab/scripts/security-group/plan.sh" >}}). Consulte o [guia de WorkflowTemplates do Argo](https://argo-workflows.readthedocs.io/en/latest/workflow-templates/) para criar os seus.

O lab manual acrescenta a pausa e o [HTML de revisão]({{< site-asset "examples/eks-lab/reports/plan-review.html" >}}). No lab OPA, a [política Rego]({{< site-asset "examples/eks-lab/policies/policy.rego" >}}) decide o que fazer. Veja [como funciona]({{< relref "/docs/how-it-works" >}}) para entender como essas peças se conectam.

[Personalize o Argo]({{< relref "/docs/argo-customization" >}}) · [Diagnostique uma falha]({{< relref "/docs/operations/troubleshooting" >}}) · [Limpe o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

---
title: Quickstart no EKS
description: Prepare um EKS isolado e execute três cenários de Terraform na AWS.
weight: 15
aliases: ["/docs/getting-started/eks/"]
---

Você vai criar um Security Group com Terraform e acompanhar a execução no Argo. Uma **IaCStack** é o pedido que você envia ao Kubernetes. O **controller** lê esse pedido, encontra o workflow escolhido e acompanha a tentativa. O **Argo** executa as etapas. O **runner** é o pod em que o Terraform planeja e aplica a mudança na AWS.

[1. Apply direto de Security Group]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}})

Cada cenário depende apenas da preparação desta página. Faça os três na ordem para comparar os fluxos ou vá direto ao cenário que quer testar. A imagem de runner e a versão do controller são as mesmas; muda a receita selecionada pela stack.

> Se você já executou uma versão anterior com o alias `governed-aws-sg`, encerre aquelas stacks com os manifests da versão anterior antes de substituir os aliases. O roteiro abaixo parte de um lab novo.

## 1. Prepare o sandbox na AWS

Use um **cluster EKS existente e isolado** em uma conta sandbox na região `us-east-1`, com nós Linux/amd64. Os exemplos criam recursos AWS reais e podem gerar custos. Se ainda não tiver um cluster, siga o [guia de criação de clusters EKS da AWS](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html) antes de voltar ao lab. Não use um cluster de produção.

O controller, o CRD e o contrato de execução são os mesmos do Kubernetes. Só o workflow e o runner precisam acessar a AWS. Garanta conectividade com a API Kubernetes, endpoints AWS usados pelo lab, Git e registries de imagens e providers. Use Bash, Git, AWS CLI v2, kubectl, Helm 3+ e jq em uma sessão autorizada.

**S3.** Prepare um [bucket de uso geral](https://docs.aws.amazon.com/AmazonS3/latest/userguide/create-bucket-overview.html) privado, exclusivo deste lab, na mesma região. Mantenha o bloqueio de acesso público ativo, habilite versionamento e criptografia em repouso. As permissões de exemplo não incluem acesso KMS; se o sandbox exigir SSE-KMS, ajuste as permissões tanto da chave quanto do bucket. O prefixo `states/` armazena state e arquivos de lock por stack; não desligue o lock e não expire state com a regra de retenção de artefatos. O prefixo `artifacts/` recebe workspaces privados, planos e relatórios por tentativa. Preserve-os enquanto houver aprovação pendente.

**Identidade.** Prepare [EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html), com o [agente](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) quando necessário. Depois de renderizar os arquivos, use as políticas indicadas abaixo, revisadas pelo administrador da sandbox. Separe as três funções IAM e [associe cada uma à ServiceAccount indicada](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) no namespace `argo-workflows`. O arquivo `pod-trust.json` é um exemplo de trust: substitua `LAB_CLUSTER_NAME` e `LAB_SERVICE_ACCOUNT` pelo cluster e pela conta de serviço de cada função. Preserve as tags de sessão usadas nas condições do exemplo.

| Identidade | Política do lab | Acesso |
| --- | --- | --- |
| `iacstack-aws-sg` | `rendered/sg-permissions.json` | Runner dos labs de Security Group direto e manual. Acessa os recursos EC2 e os prefixos de state e artefatos de SG. |
| `iacstack-opa-aws` | `rendered/opa-permissions.json` | Runner do lab de OPA. Acessa os recursos AWS do cenário S3/VPC e seus prefixos de state e artefatos. |
| ServiceAccount do deployment `argo-workflows-server` | `rendered/reader-permissions.json` | Leitor dos relatórios HTML. Não precisa ler o state nem o workspace do runner. |

A conta humana usa o RBAC de revisão do Argo, não a identidade AWS de um runner. Os manifests concedem aos runners permissões Kubernetes para publicar resultados e obter o claim de execução nas stacks previstas. O controller não deve receber nenhuma dessas funções IAM. As políticas são exemplos com escopo restrito; valide-as na sua conta antes de aplicar mudanças.

## 2. Confirme o contexto e renderize os arquivos

Use o mesmo terminal nos próximos passos. Substitua os dois valores de exemplo pelo nome do cluster e do bucket já preparados. Use a sessão AWS da conta sandbox e selecione o contexto Kubernetes desse EKS. Confirme a conta e o ID da VPC antes de prosseguir.

```bash
export AWS_REGION=us-east-1
CLUSTER=your-existing-sandbox-cluster
BUCKET=your-existing-private-lab-bucket
aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION"
kubectl config current-context
kubectl get nodes
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
VPC=$(aws eks describe-cluster --name "$CLUSTER" --region "$AWS_REGION" \
  --query cluster.resourcesVpcConfig.vpcId --output text)
printf 'Account: %s\nVPC: %s\nBucket: %s\n' "$ACCOUNT" "$VPC" "$BUCKET"
```

A revisão padrão fixa os manifests usados com a versão `0.1.0-alpha.2`. Para testar um PR antes do merge, defina `LAB_EXAMPLES_REF` com a branch dele. Comece em um diretório vazio e pare se o checkout falhar.

```bash
git clone --no-checkout https://github.com/iacstack/iac-stack-controller.git
LAB_EXAMPLES_REF=${LAB_EXAMPLES_REF:-1729f6a599716be7c7cdb3b60d032745f420677d}
git -C iacstack-controller fetch origin "$LAB_EXAMPLES_REF" &&
  git -C iacstack-controller checkout --detach FETCH_HEAD &&
  cp -R iacstack-controller/website/static/examples/eks-lab ./eks-lab &&
  cd eks-lab
mkdir -p rendered
for f in *.yaml *-permissions.json; do
  sed -e "s/LAB_ACCOUNT_ID/$ACCOUNT/g" -e "s/LAB_STATE_BUCKET/$BUCKET/g" \
      -e "s/LAB_VPC_ID/$VPC/g" "$f" > "rendered/$f"
done
```

## 3. Prepare o Argo Workflows

Reutilize uma instalação compatível que monitore o namespace `argo-workflows`. Se o Argo ainda não estiver instalado, use a versão do lab no sandbox:

```bash
helm upgrade --install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.18 \
  --namespace argo-workflows --create-namespace --wait --timeout 5m
```

Confirme os CRDs do Argo, instale as ServiceAccounts do lab e seu RBAC de revisão, e localize a ServiceAccount real do servidor:

```bash
kubectl wait --for=condition=Established \
  crd/workflows.argoproj.io crd/workflowtemplates.argoproj.io \
  crd/workflowtaskresults.argoproj.io --timeout=120s
kubectl apply -f rendered/shared.yaml -f rendered/reviewer-rbac.yaml
kubectl -n argo-workflows create role iacstack-quickstart-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n argo-workflows get deployment argo-workflows-server \
  -o jsonpath='{.spec.template.spec.serviceAccountName}{"\n"}'
```

Os dois runners usam a Role `iacstack-quickstart-results` para publicar resultados de tarefas no Argo.

Conclua agora as três associações de Pod Identity do passo 1 e verifique o namespace e as ServiceAccounts exibidos antes de continuar:

```bash
aws eks list-pod-identity-associations --cluster-name "$CLUSTER" --region "$AWS_REGION" \
  --query 'associations[].[namespace,serviceAccount,associationId]' --output table
```

Aguarde a propagação da associação antes de recriar os pods do servidor no passo 5. Se uma ServiceAccount já estiver associada, confirme a função e a política existentes com o administrador antes de usar o ambiente.

## 4. Instale o controller e os workflows do lab

Os values renderizados registram as três receitas EKS, o namespace e as ServiceAccounts. Use-os em uma instalação dedicada: a lista de aliases do lab substitui a lista de uma instalação existente. Os exemplos EKS sempre definem o alias em `spec.workflowRef.name`; não é preciso executar o quickstart de ConfigMap.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.1.0-alpha.2 --namespace platform-system --create-namespace \
  --values rendered/controller-values.yaml --wait --timeout 4m
kubectl wait --for=condition=Established crd/iacstacks.iacstack.io --timeout=120s
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl apply -f rendered/sg-workflow.yaml -f rendered/opa-workflow.yaml
kubectl -n argo-workflows get workflowtemplate \
  iacstack-direct-aws-sg iacstack-manual-aws-sg iacstack-governed-opa-aws
```

Os administradores com permissão de impersonação podem confirmar que o runner de cada tipo tem acesso ao subrecurso de status para obter o claim. Confira também se os runners podem publicar resultados no Argo. Todos os comandos devem retornar `yes`:

```bash
kubectl auth can-i patch iacstacks.iacstack.io/direct-apply-security-group --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-aws-sg -n platform-system
kubectl auth can-i patch iacstacks.iacstack.io/opa-s3-private --subresource=status \
  --as=system:serviceaccount:argo-workflows:iacstack-opa-aws -n platform-system
for runner in iacstack-aws-sg iacstack-opa-aws; do
  kubectl -n argo-workflows auth can-i create workflowtaskresults.argoproj.io \
    --as="system:serviceaccount:argo-workflows:$runner"
done
```

## 5. Abra a interface do Argo

Em uma instalação dedicada com o chart `2.0.18`, aplique os values do lab para autenticação `client` e TLS. Reinicie o deployment para garantir que o servidor use a associação de Pod Identity configurada. Em uma instalação compatível que você já tem, preserve a configuração de autenticação autorizada e consulte [Acessar o Argo Workflows]({{< relref "/docs/operations/argo-ui" >}}).

```bash
helm upgrade argo-workflows argo-workflows --repo https://argoproj.github.io/argo-helm \
  --version 2.0.18 -n argo-workflows --reuse-values -f rendered/argo-values.yaml \
  --set server.secure=true --set 'server.authModes[0]=client' --wait
kubectl -n argo-workflows rollout restart deployment/argo-workflows-server
kubectl -n argo-workflows rollout status deployment/argo-workflows-server --timeout=180s
kubectl -n argo-workflows create token iacstack-reviewer --duration=1h
kubectl -n argo-workflows port-forward svc/argo-workflows-server 2746:2746
```

Abra [https://localhost:2746](https://localhost:2746), faça login com o token de curta duração e selecione `argo-workflows`. O token identifica a ServiceAccount de revisão do lab; mantenha-o local. Deixe o port-forward aberto em outro terminal e escolha um cenário:

[1. Apply direto]({{< relref "/docs/eks-labs/direct-apply" >}}) · [2. Aprovação manual]({{< relref "/docs/eks-labs/manual-approval" >}}) · [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Encerrar o lab]({{< relref "/docs/eks-labs/cleanup" >}})

## Como ler os arquivos do laboratório

Abra a pasta `website/static/examples/eks-lab/` no repositório. Siga uma solicitação de SG por estes arquivos, na ordem em que as peças se conectam.

| Abra | Procure | O que isso explica |
|---|---|---|
| [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/direct-stack.yaml) | `spec.workflowRef.name` | A stack pede o alias `direct-aws-sg` e passa `vpc_id` ao módulo. Para testar a aprovação, `manual-stack.yaml` escolhe o alias `manual-aws-sg`. |
| [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml) | `workflows[].templateRef.name` | O registro do alias aponta para iacstack-direct-aws-sg no namespace argo-workflows e escolhe a ServiceAccount do executor. |
| [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/sg-workflow.yaml) | `entrypoint: pipeline` | O arquivo registra dois WorkflowTemplates independentes: direto e manual. O template interno chamado pipeline lista os passos e suas condições. A implementação de cada passo está no mesmo arquivo, em spec.templates. |
| [shared.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/shared.yaml) | `report.jq` | O filtro gera o Plan Review nos três cenários e o HTML da decisão apenas no cenário com OPA. |

Ao enviar uma IaCStack, o controller cria um **Workflow** para aquela tentativa. É esse objeto que você abre no Argo. Para entender por que um nó apareceu ou foi pulado, volte ao **WorkflowTemplate** e procure seu nome em `pipeline.steps`. Para encontrar a tentativa atual a partir da stack, leia `status.execution.workflow`.

---
title: 3. Governança com OPA
weight: 30
aliases: ["/docs/tutorials/opa-governance/"]
---

Use o conteúdo do plano para decidir entre três caminhos. Um bucket privado segue automaticamente, um bucket público é bloqueado e uma nova VPC aguarda revisão humana.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-opa-aws
cat rendered/opa-s3-private.yaml
```

Em `opa-s3-private.yaml`, `spec.workflowRef.name: governed-opa-aws` seleciona o alias registrado em `controller-values.yaml`. Leia as raízes s3.tf e vpc.tf em opa-workflow.yaml. Elas chamam terraform-aws-modules/s3-bucket/aws 4.1.2 e terraform-aws-modules/vpc/aws 5.19.0 pelo provider hashicorp/aws. O nome da stack escolhe a raiz e os parâmetros. policy.rego avalia o plano gerado.

### Onde está a pipeline deste cenário?

**Pedido:** [opa-s3-private.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-s3-private.yaml), [opa-s3-public.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-s3-public.yaml) e [opa-vpc.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-vpc.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/controller-values.yaml#L36) · **Pipeline completa:** [opa-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-workflow.yaml#L304).

As três stacks selecionam o mesmo alias. Siga `plan → observe → policy` no YAML. O primeiro passo gera as mudanças propostas pelo Terraform. O segundo reúne a observação de Flow Logs da VPC quando aplicável. O terceiro avalia esses dados com as regras de `policy.rego` do próprio arquivo. `governance-review` publica a decisão. Procure os passos condicionais `manual-approval`, `apply` e `policy-denied` para ver como a mesma pipeline atende aos três resultados.

**Siga o resultado até a stack.** O passo [authorize](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-workflow.yaml#L647) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/opa-workflow.yaml#L748), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

## 2. Solicite a execução

```bash
kubectl apply --dry-run=server -f rendered/opa-s3-private.yaml
kubectl apply -f rendered/opa-s3-private.yaml
kubectl -n platform-system get iacstack opa-s3-private -w
```

Quando a tentativa aparecer, encerre o watch com Ctrl+C. Copie o nome retornado abaixo e abra o workflow com esse nome na lista do Argo.

```bash
STACK=opa-s3-private
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Leia o plano no Argo

No grafo, abra **Terraform-Plan → Artifacts → plan-review**. Confira o endereço do recurso e a ação proposta. Abra **Logs → main** para ver o diff completo. Em **OPA-Governance-Review → Artifacts → policy-review**, compare o fingerprint do plano e leia a decisão. Ambos os HTMLs pertencem à tentativa que você abriu.

No bucket privado, espere AutoApply e Verified. Confirme os quatro bloqueios de acesso público. Em seguida, submeta o manifesto público.

```bash
aws s3api get-public-access-block --bucket "iacstack-opa-s3-private-$ACCOUNT-use1"
kubectl apply -f rendered/opa-s3-public.yaml
kubectl -n platform-system get iacstack opa-s3-public -w
```

Repita a consulta de WF do passo 2 usando STACK=opa-s3-public. Em policy-review, leia Deny. No grafo, policy-denied conclui e apply fica Skipped. O status técnico Succeeded mostra que o workflow cumpriu a negativa. A stack apresenta Blocked / PolicyDenied. No ensaio o HeadBucket retornou 404; um 403 deixa a existência inconclusiva.

![OPA negou o plano público]({{< site-asset "images/tutorials/opa-s3-deny.png" >}})

```bash
kubectl -n platform-system get iacstack opa-s3-public -o json | jq '.status'
aws s3api head-bucket --bucket "iacstack-opa-s3-public-$ACCOUNT-use1"
```

## 4. Revise uma VPC antes de criá-la

```bash
kubectl apply -f rendered/opa-vpc.yaml
kubectl -n platform-system get iacstack opa-vpc -w
```

Selecione a nova tentativa usando STACK=opa-vpc. Confira a criação da VPC com CIDR 10.90.0.0/24 e a decisão RequireApproval. Aprove o plano como no cenário manual. Espere Verified / ManualApproval e consulte a EC2. O manifesto configura DriftCheck a cada dois minutos.

```bash
aws ec2 describe-vpcs --filters Name=tag:Name,Values=iacstack-opa-vpc \
  Name=tag:Project,Values=iacstack-lab --query 'Vpcs[].[VpcId,CidrBlock,State]'
```

[Personalizar o Argo Workflows]({{< relref "/docs/argo-customization" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

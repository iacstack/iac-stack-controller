---
title: 3. Governança com OPA
weight: 30
aliases: ["/docs/tutorials/opa-governance/"]
---

Você pode executar este cenário logo após o setup. O OPA usa as regras de `policy.rego` para selecionar um de três caminhos a partir do plano Terraform. Um bucket privado segue automaticamente, um bucket público é bloqueado e uma nova VPC aguarda revisão humana.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-opa-aws
cat rendered/opa-s3-private.yaml
```

Em `opa-s3-private.yaml`, `spec.workflowRef.name: governed-opa-aws` seleciona o alias registrado em `controller-values.yaml`. Leia as raízes s3.tf e vpc.tf em opa-workflow.yaml. Elas chamam terraform-aws-modules/s3-bucket/aws 4.1.2 e terraform-aws-modules/vpc/aws 5.19.0 pelo provider hashicorp/aws. O nome da stack escolhe a raiz e os parâmetros. policy.rego avalia o plano gerado.

### Onde está a pipeline deste cenário?

**Pedido:** [opa-s3-private.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-s3-private.yaml), [opa-s3-public.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-s3-public.yaml) e [opa-vpc.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-vpc.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml) · **Pipeline completa:** [opa-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-workflow.yaml#L304).

As três stacks selecionam o mesmo alias. Siga `plan → observe → policy` no YAML. O primeiro passo gera as mudanças propostas pelo Terraform. O segundo reúne a observação de Flow Logs da VPC quando aplicável. O terceiro avalia esses dados com as regras de `policy.rego` do próprio arquivo. `governance-review` publica a decisão. Procure os passos condicionais `manual-approval`, `apply` e `policy-denied` para ver como a mesma pipeline atende aos três resultados.

**Siga o resultado até a stack.** O passo [authorize](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-workflow.yaml#L647) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/opa-workflow.yaml#L748), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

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

## 3. Leia o Plan Review e a OPA Decision

As imagens abaixo foram renderizadas com o template de relatório do projeto e dados ilustrativos. Elas não são capturas de uma execução no EKS.

Abra os dois relatórios HTML da mesma tentativa:

1. **Terraform-Plan → Artifacts → plan-review**: confira a ação proposta, o endereço do recurso e o fingerprint do plano. O relatório mostra atributos selecionados. Para ver o diff inteiro, abra **Logs → main** do mesmo nó.

   ![Exemplo completo do Plan Review de S3, com metadados, contagens e os recursos do plano]({{< site-asset "images/tutorials/opa-plan-review-full.png" >}})

2. **OPA-Governance-Review → Artifacts → policy-review**: confira o resultado das regras e compare o fingerprint com o Plan Review. O primeiro HTML mostra o que o Terraform propõe. O segundo explica o caminho escolhido pelo OPA.

   ![Exemplo completo da OPA Decision, com metadados, fingerprint e a decisão sobre o plano]({{< site-asset "images/tutorials/opa-policy-review-full.png" >}})

## 4. Confira a criação do bucket privado

1. No Policy Review, espere `AutoApply`. Depois do Apply, a stack deve informar `Verified`:

   ```bash
   kubectl -n platform-system get iacstack opa-s3-private -o json | jq '.status'
   ```

2. Confira o bucket exato na AWS. Os quatro campos de `PublicAccessBlockConfiguration` devem ser `true`:

   ```bash
   aws s3api get-public-access-block --region us-east-1 \
     --bucket "iacstack-opa-s3-private-$ACCOUNT-use1"
   ```

## 5. Confira a negativa do plano público

```bash
kubectl apply --dry-run=server -f rendered/opa-s3-public.yaml
kubectl apply -f rendered/opa-s3-public.yaml
kubectl -n platform-system get iacstack opa-s3-public -w
```

1. Encerre o watch com Ctrl+C e repita a consulta do workflow do passo 2 com `STACK=opa-s3-public`. No HTML de Policy Review, espere `Deny`. No grafo, `policy-denied` conclui e `apply` é pulado. O estado técnico `Succeeded` significa que o workflow cumpriu a negativa; a stack deve mostrar `Blocked` e `PolicyDenied`.
2. Consulte o bucket por nome. Com a conta e as permissões corretas, `404` indica ausência. `403` não confirma se o bucket existe; confira a identidade AWS e as permissões antes de concluir.

   ```bash
   kubectl -n platform-system get iacstack opa-s3-public -o json | jq '.status'
   aws s3api head-bucket --region us-east-1 \
     --bucket "iacstack-opa-s3-public-$ACCOUNT-use1"
   ```

## 6. Revise e confirme a criação da VPC

```bash
kubectl apply --dry-run=server -f rendered/opa-vpc.yaml
kubectl apply -f rendered/opa-vpc.yaml
kubectl -n platform-system get iacstack opa-vpc -w
```

1. Repita a consulta do workflow com `STACK=opa-vpc`. Veja a criação da VPC com CIDR `10.90.0.0/24` no Plan Review e a decisão `RequireApproval` no Policy Review. O Argo não aplica antes da revisão humana.
2. Em **Manual-Approval → Resume**, escolha **Approve**, informe uma CHG de exemplo e um comentário de revisão. Após o Apply, confira o status da stack:

   ```bash
   kubectl -n platform-system get iacstack opa-vpc -o json | jq '.status'
   ```

3. Consulte a VPC na AWS. O esperado é uma linha com o ID `vpc-…`, o CIDR do plano e estado `available`. O manifesto agenda `DriftCheck` a cada dois minutos depois da criação.

   ```bash
   aws ec2 describe-vpcs --region us-east-1 \
     --filters Name=tag:Name,Values=iacstack-opa-vpc Name=tag:Project,Values=iacstack-lab \
     --query 'Vpcs[].[VpcId,CidrBlock,State]' --output table
   ```

[Personalizar o Argo Workflows]({{< relref "/docs/argo-customization" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

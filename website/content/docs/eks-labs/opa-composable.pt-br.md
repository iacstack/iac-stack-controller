---
title: Composição avançada — OPA · histórico
weight: 52
---

> **Exercício histórico.** Use os arquivos e a configuração do laboratório original. Para começar no EKS, siga o [Quickstart com S3]({{< relref "/docs/eks-labs/s3" >}}). Mantenha os manifestos, as roles e os passos de limpeza de cada laboratório separados.

**AWS sandbox · Requer configuração EKS, role para OPA e acesso ao Argo · Reserve 20–30 min.**

## O que você vai testar

Você pode executar este cenário logo após o setup. O OPA usa as regras de `policy.rego` para selecionar um de três caminhos a partir do plano Terraform. Um bucket privado segue automaticamente, um bucket público é bloqueado e uma nova VPC aguarda revisão humana.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-opa-aws
cat rendered/opa-s3-private.yaml
```

Em `opa-s3-private.yaml`, `spec.workflowRef.name: governed-opa-aws` seleciona o alias registrado em `controller-values.yaml`. Abra `terraform/governed/s3.tf` e `terraform/governed/vpc.tf`. Elas chamam terraform-aws-modules/s3-bucket/aws 4.1.2 e terraform-aws-modules/vpc/aws 5.19.0 pelo provider hashicorp/aws. O nome da stack escolhe a raiz e os parâmetros. policy.rego avalia o plano gerado.

### Onde está a pipeline deste cenário?

**Pedido:** [opa-s3-private.yaml]({{< site-asset "examples/eks-lab/opa-s3-private.yaml" >}}), [opa-s3-public.yaml]({{< site-asset "examples/eks-lab/opa-s3-public.yaml" >}}) e [opa-vpc.yaml]({{< site-asset "examples/eks-lab/opa-vpc.yaml" >}}) · **Registro do alias:** [controller-values.yaml]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) · **Pipeline completa:** [opa.yaml]({{< site-asset "examples/eks-lab/workflows/opa.yaml" >}}).

As três stacks selecionam o mesmo alias. Siga `plan → observe → policy` no YAML. O primeiro passo gera as mudanças propostas pelo Terraform. O segundo reúne a observação de Flow Logs da VPC quando aplicável. O terceiro avalia esses dados com as regras de `policy.rego` do próprio arquivo. `governance-review` publica a decisão. Procure os passos condicionais `manual-approval`, `apply` e `policy-denied` para ver como a mesma pipeline atende aos três resultados.

**Siga o resultado até a stack.** O passo [authorize]({{< site-asset "examples/eks-lab/scripts/governed/authorize.sh" >}}) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply]({{< site-asset "examples/eks-lab/scripts/governed/apply.sh" >}}), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

![A política do OPA permite a aplicação direta, exige aprovação ou bloqueia a mudança]({{< site-asset "diagrams/workflow-opa.pt-br.svg" >}})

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

No primeiro caso, confira a proposta do bucket privado e a decisão `AutoApply`.

Abra os dois relatórios HTML da mesma tentativa:

1. **Terraform-Plan → Artifacts → plan-review**: confira a ação proposta, o endereço do recurso e o fingerprint do plano. O relatório mostra atributos selecionados. Para ver o diff inteiro, abra **Logs → main** do mesmo nó.

2. **OPA-Governance-Review → Artifacts → policy-review**: confira o resultado das regras e compare o fingerprint com o Plan Review. O primeiro HTML mostra o que o Terraform propõe. O segundo explica o caminho escolhido pelo OPA.

## 4. Confira a criação do bucket privado

1. No Policy Review, espere `AutoApply`. Depois do Apply, a stack deve informar `Verified`:

   ```bash
   kubectl -n platform-system get iacstack opa-s3-private -o json | jq '.status'
   ```

2. Confira o bucket exato na AWS. Os quatro campos de `PublicAccessBlockConfiguration` devem ser `true`:

   ```bash
   bash lab-aws.sh s3api get-public-access-block \
     --bucket "iacstack-opa-s3-private-$(cat rendered/aws-account)-$(cat rendered/s3-suffix)"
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
   bash lab-aws.sh s3api head-bucket \
     --bucket "iacstack-opa-s3-public-$(cat rendered/aws-account)-$(cat rendered/s3-suffix)"
   ```

As duas capturas históricas mostram o mesmo plano público bloqueado. O rótulo `PROD` faz parte da captura. Execute o laboratório somente em sandbox.

[![Exemplo completo do Plan Review de S3, com metadados, contagens e os recursos do plano]({{< site-asset "images/tutorials/opa-plan-review-full.png" >}})]({{< site-asset "images/tutorials/opa-plan-review-full.png" >}})

[![Exemplo completo da OPA Decision, com metadados, fingerprint e a decisão sobre o plano]({{< site-asset "images/tutorials/opa-policy-review-full.png" >}})]({{< site-asset "images/tutorials/opa-policy-review-full.png" >}})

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
   bash lab-aws.sh ec2 describe-vpcs \
     --filters Name=tag:Name,Values=iacstack-opa-vpc Name=tag:Project,Values=iacstack-lab \
     --query 'Vpcs[].[VpcId,CidrBlock,State]' --output table
   ```

[Personalizar o Argo Workflows]({{< relref "/docs/argo-customization" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

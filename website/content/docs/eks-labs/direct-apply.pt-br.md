---
title: 1. Apply direto de Security Group
weight: 10
aliases: ["/docs/tutorials/direct-apply/"]
---

Crie um Security Group vazio na VPC do laboratório. Você verá o Terraform propor um recurso e o Argo seguir automaticamente até o apply.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-direct-aws-sg
cat rendered/direct-stack.yaml
```

![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-direct.pt-br.svg" >}})

### Onde está a pipeline deste cenário?

**Pedido:** [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/direct-stack.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/controller-values.yaml#L21) · **Pipeline completa:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/1729f6a599716be7c7cdb3b60d032745f420677d/website/static/examples/eks-lab/sg-workflow.yaml).

Abra o `WorkflowTemplate` chamado `iacstack-direct-aws-sg`. O `entrypoint: pipeline` chama **Validate → Plan → Apply**. Validate verifica a configuração Terraform; Plan salva a proposta e gera o HTML; Apply usa o plano salvo se houver alterações. Não há OPA, escolha de política nem pausa para aprovação.

Plan e Apply ainda usam a autorização técnica do controller para vincular a execução ao plano salvo. Isso acontece automaticamente e não pede decisão humana. O runner registra o resultado em `execution-result`, a saída que o controller lê para atualizar a stack.

### Siga a intenção até o Terraform

Em `rendered/direct-stack.yaml`, `sourceRef` declara repositório, caminho e revisão; neste exemplo, `version: v4.13.0` seleciona uma tag. `workflowRef.name` escolhe um workflow registrado. `inputs` é um mapa que o workflow interpreta. Em `sg-workflow.yaml`, procure `iacstack intent read` no passo `plan`: é ali que o runner lê a intenção.

Usamos o módulo comunitário `terraform-aws-modules/security-group/aws` e o provider `hashicorp/aws`, da HashiCorp. No CR, `spec.inputs.vpc_id` é o valor que o módulo recebe. Este é o manifesto após a renderização, com um ID ilustrativo:

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: direct-apply-security-group
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/terraform-aws-modules/terraform-aws-security-group.git
    path: examples/complete
    version: v4.13.0
  workflowRef:
    name: direct-aws-sg
  inputs:
    vpc_id: "vpc-0123456789abcdef0"
  lifecycle:
    deletionPolicy: Retain
```

No passo `plan` de `sg-workflow.yaml`, o runner lê `.intent.inputs.vpc_id`, confere se é a VPC permitida na sandbox e exporta `TF_VAR_vpc_id`. A raiz Terraform no mesmo YAML passa `var.vpc_id` ao módulo. O controller encaminha os inputs; o workflow define como eles viram variáveis do Terraform.

Para usar seu próprio módulo, aponte `sourceRef` para seu repositório, caminho e revisão e selecione um WorkflowTemplate que o aceite. Esse workflow pode mapear seus `spec.inputs` para variáveis do Terraform e usar seu runner, backend e permissões. O template do lab confere de propósito o repositório, o caminho e os nomes das stacks, então não basta trocar só o `sourceRef` nesse template. Veja [Traga sua própria pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}) para adaptar o exemplo.

## 2. Solicite a execução

```bash
kubectl apply --dry-run=server -f rendered/direct-stack.yaml
kubectl apply -f rendered/direct-stack.yaml
kubectl -n platform-system get iacstack direct-apply-security-group -w
```

Quando a tentativa aparecer, encerre o watch com Ctrl+C. Copie o nome retornado abaixo e abra o workflow com esse nome na lista do Argo.

```bash
STACK=direct-apply-security-group
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Leia o plano no Argo

No grafo, abra **Terraform-Plan → Artifacts → plan-review**. Na primeira execução, procure uma criação e confirme o endereço do Security Group. O relatório HTML apresenta atributos selecionados; para conferir o diff inteiro, abra **Logs → main** no mesmo nó.

A imagem a seguir mostra o Plan Review completo, renderizado a partir do HTML original de uma execução anterior no EKS. Aquela execução usava a versão anterior do workflow; siga as etapas acima para o lab atual.

![Plan Review completo: cabeçalho, dados da stack, contagens e detalhes do recurso]({{< site-asset "images/tutorials/direct-sg-plan-full.png" >}})

O Argo segue para **Terraform-Apply** sem pausa. Se o plano não tiver mudanças, a stack informa `NoChanges` e o Apply não roda.

## 4. Confira o efeito na AWS

1. Aguarde **Terraform-Apply** terminar no Argo. Confira `Verified` na stack:

   ```bash
   kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
   ```

2. Na mesma sessão AWS do setup, liste os Security Groups com o nome esperado na VPC do lab. A primeira coluna mostra o ID criado (prefixo `sg-`):

   ```bash
   aws ec2 describe-security-groups --region us-east-1 \
     --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=iacstack-lab-sg" \
     --query 'SecurityGroups[].[GroupId,GroupName,VpcId]' --output table
   ```

3. O esperado é uma linha com o nome `iacstack-lab-sg` e o ID da sua VPC. Se você já tem o ID retornado acima, pode confirmar o grupo diretamente:

   ```bash
   read -r -p 'ID do Security Group retornado pela AWS: ' SG_ID
   aws ec2 describe-security-groups --region us-east-1 --group-ids "$SG_ID" \
     --query 'SecurityGroups[].[GroupId,GroupName,VpcId]' --output table
   ```

[2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

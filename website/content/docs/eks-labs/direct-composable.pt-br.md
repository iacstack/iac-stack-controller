---
title: Composição avançada — Aplicação direta · histórico
weight: 51
---

> **Exercício histórico.** Use os arquivos e a configuração do laboratório original. Para começar no EKS, siga o [Quickstart com S3]({{< relref "/docs/eks-labs/s3" >}}). Mantenha os manifestos, as roles e os passos de limpeza de cada laboratório separados.

**AWS sandbox · Requer preparação separada do laboratório · Reserve 10–15 min para o exemplo de Security Group.**

Aplique o manifesto preparado no [guia EKS]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab). Este cenário cria um Security Group na VPC de sandbox sem aguardar aprovação humana.

## 1. Envie e confira a stack

```bash
kubectl config current-context
kubectl apply --dry-run=server -f rendered/direct-stack.yaml
kubectl apply -f rendered/direct-stack.yaml
kubectl -n platform-system wait --for=condition=Ready iacstack/direct-apply-security-group --timeout=5m
kubectl -n platform-system get iacstack direct-apply-security-group
```

Confira o recurso na AWS na mesma sessão usada no setup:

```bash
bash lab-aws.sh ec2 describe-security-groups \
  --filters "Name=vpc-id,Values=$(cat rendered/vpc-id)" "Name=group-name,Values=iacstack-lab-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName,VpcId]' --output table
```

Espere uma linha para `iacstack-lab-sg`, com ID `sg-…` e a VPC do lab.

## 2. Limpe ou explore

Para remover o recurso, siga a [limpeza pelo Terraform]({{< relref "/docs/eks-labs/cleanup" >}}). A stack usa `Retain`: apagar só o CR não apaga o Security Group. Mantenha o cluster, o acesso do runner e o state até confirmar a remoção.

Quer revisar o plano antes do apply? Veja o [cenário com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}).

## Como a intenção chega ao Terraform

**Pedido:** [direct-stack.yaml]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}) · **Registro do alias:** [controller-values.yaml]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) · **Pipeline completa:** [direct.yaml]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}).

Abra o `WorkflowTemplate` chamado `iacstack-direct-aws-sg`. O `entrypoint: pipeline` chama **Validate → Plan → Apply**. Validate verifica a configuração Terraform; Plan mostra a proposta no log e salva o plano para o Apply. Se houver mudanças, o Argo segue direto para Apply. Não tem relatório HTML, OPA nem pausa para aprovação.

Plan e Apply ainda usam a autorização técnica do controller para vincular a execução ao plano salvo. Isso acontece automaticamente e não pede decisão humana. O runner registra o resultado em `execution-result`, a saída que o controller lê para atualizar a stack.

### Siga a intenção até o Terraform

Em `rendered/direct-stack.yaml`, `sourceRef` declara repositório, caminho e revisão; neste exemplo, `version: v4.13.0` seleciona uma tag. `workflowRef.name` escolhe um workflow registrado. `inputs` é um mapa que o workflow interpreta. Siga o passo `plan` de `workflows/direct.yaml` até `scripts/security-group/plan.sh` e procure `iacstack intent read`: é ali que o runner lê a intenção.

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

No passo `plan` do workflow direto, o runner lê `.intent.inputs.vpc_id`, confere se é a VPC permitida na sandbox e exporta `TF_VAR_vpc_id`. A raiz Terraform em `terraform/security-group/main.tf` passa `var.vpc_id` ao módulo. O controller encaminha os inputs; o workflow define como eles viram variáveis do Terraform.

Para usar seu próprio módulo, aponte `sourceRef` para seu repositório, caminho e revisão e selecione um WorkflowTemplate que o aceite. Esse workflow pode mapear seus `spec.inputs` para variáveis do Terraform e usar seu runner, backend e permissões. O template do lab confere de propósito o repositório, o caminho e os nomes das stacks, então não basta trocar só o `sourceRef` nesse template. Consulte [Use um workflow existente]({{< relref "/docs/tutorials/bring-your-own" >}}) para adaptar o exemplo.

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
kubectl -n argo-workflows get workflowtemplate iacstack-governed-aws-sg
cat rendered/direct-stack.yaml
```


![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-direct.pt-br.svg" >}})

### Onde está a pipeline deste cenário?

**Pedido:** [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/direct-stack.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/controller-values.yaml#L21) · **Pipeline completa:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Abra a pipeline no último link. Em `steps`, leia primeiro `plan`, `policy`, `governance-review` e `progress`. Esses passos salvam o plano, avaliam a política, publicam a revisão e informam o progresso. Veja a condição `when` de `manual-approval`: ela só abre o gate para RequireApproval. Neste cenário a decisão é AutoApply.

**Siga o resultado até a stack.** O passo [authorize](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L442) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L536), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

### Siga a intenção até o Terraform

Em `rendered/direct-stack.yaml`, `sourceRef` declara repositório, caminho e revisão; neste exemplo, `version: v4.13.0` seleciona uma tag. `workflowRef.name` escolhe um workflow registrado. `inputs` é um mapa que o workflow interpreta. Em `sg-workflow.yaml`, procure `iacstack intent read` no passo `plan`: é ali que o runner lê a intenção.

Usamos o módulo comunitário `terraform-aws-modules/security-group/aws` e o provider `hashicorp/aws`, da HashiCorp. No CR, `spec.inputs.vpc_id` é o valor que o módulo recebe. `policy_mode: auto` também vem do CR, mas serve à política de aprovação. Este é o manifesto após a renderização, com um ID ilustrativo:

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
    name: governed-aws-sg
  inputs:
    vpc_id: "vpc-0123456789abcdef0"
    policy_mode: auto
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

No grafo, abra **Terraform-Plan → Artifacts → plan-review**. Confira o endereço do recurso e a ação proposta. Abra **Logs → main** para ver o diff completo. Em **OPA-Governance-Review → Artifacts → policy-review**, compare o fingerprint do plano e leia a decisão. Ambos os HTMLs pertencem à tentativa que você abriu.

![Um SG proposto para criação]({{< site-asset "images/tutorials/direct-sg-plan.png" >}})

Na criação inicial, procure uma adição e AutoApply. O gate fica Skipped e o workflow verifica autorização e claim antes de aplicar o plano salvo. É possível abrir o relatório depois da conclusão.

## 4. Confira o efeito na AWS

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" \
  "Name=group-name,Values=iacstack-lab-sg" --query 'SecurityGroups[].[GroupId,GroupName]' --output table
```

O aceite é Verified e um SG com o nome mostrado na consulta. Se o primeiro plano for rejeitado, o alvo permanece ausente.

[2. Apply com aprovação]({{< relref "/docs/eks-labs/manual-approval" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

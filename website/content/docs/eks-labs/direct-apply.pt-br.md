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

Em `direct-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` seleciona o alias registrado em `controller-values.yaml`. Em `spec.sourceRef`, a tag v4.13.0 identifica o módulo comunitário terraform-aws-modules/security-group/aws. HashiCorp mantém o provider hashicorp/aws. O runner resolve a revisão upstream e usa a raiz Terraform do ConfigMap em sg-workflow.yaml para passar o ID da VPC e fixar a versão do módulo.

O campo `spec.inputs.policy_mode: auto` orienta a policy simplificada a seguir automaticamente quando há criação permitida.

![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-direct.pt-br.svg" >}})

### Onde está a pipeline deste cenário?

**Pedido:** [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/direct-stack.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/controller-values.yaml#L21) · **Pipeline completa:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Abra a pipeline no último link. Em `steps`, leia primeiro `plan`, `policy`, `governance-review` e `progress`. Esses passos salvam o plano, avaliam a política, publicam a revisão e informam o progresso. Veja a condição `when` de `manual-approval`: ela só abre o gate para RequireApproval. Neste cenário a decisão é AutoApply.

**Siga o resultado até a stack.** O passo [authorize](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L442) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L536), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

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

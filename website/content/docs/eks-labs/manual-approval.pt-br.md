---
title: 2. Apply com aprovação
weight: 20
aliases: ["/docs/tutorials/manual-approval/"]
---

Crie um segundo Security Group na mesma VPC. Desta vez o Terraform prepara o plano e espera você decidir no Argo antes de criar o recurso.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs" >}}). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-aws-sg
cat rendered/manual-stack.yaml
```

Em `manual-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` seleciona o alias registrado em `controller-values.yaml`. Em `spec.sourceRef`, a tag v4.13.0 identifica o módulo comunitário terraform-aws-modules/security-group/aws. HashiCorp mantém o provider hashicorp/aws. O runner resolve a revisão upstream e usa a raiz Terraform do ConfigMap em sg-workflow.yaml para passar o ID da VPC e fixar a versão do módulo.

O campo `spec.inputs.policy_mode: manual` faz a policy retornar RequireApproval para essa criação. O template mantém a mesma sequência de plan e revisão e abre um gate.

![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-manual.pt-br.svg" >}})

## 2. Solicite a execução

```bash
kubectl apply --dry-run=server -f rendered/manual-stack.yaml
kubectl apply -f rendered/manual-stack.yaml
kubectl -n platform-system get iacstack manual-approval-security-group -w
```

Quando a tentativa aparecer, encerre o watch com Ctrl+C. Copie o nome retornado abaixo e abra o workflow com esse nome na lista do Argo.

```bash
STACK=manual-approval-security-group
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Leia o plano no Argo

No grafo, abra **Terraform-Plan → Artifacts → plan-review**. Confira o endereço do recurso e a ação proposta. Abra **Logs → main** para ver o diff completo. Em **OPA-Governance-Review → Artifacts → policy-review**, compare o fingerprint do plano e leia a decisão. Ambos os HTMLs pertencem à tentativa que você abriu.

![Aprovação suspensa após os relatórios]({{< site-asset "images/tutorials/manual-sg-graph.png" >}})

Enquanto manual-approval espera, a consulta EC2 do passo seguinte deve retornar uma lista vazia para esse SG novo. Abra o nó, escolha Resume, selecione Decision = Approve, informe Change-Ticket e Review-Comments e confirme. Reject encerra a tentativa com Blocked/ApprovalRejected. A validação dos campos ocorre após a retomada.

![Campos de decisão, ticket e comentário]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 4. Confira o efeito na AWS

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,GroupName]' --output table
```

O aceite é Verified e um SG com o nome mostrado na consulta. Se o primeiro plano for rejeitado, o alvo permanece ausente.

[3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}})

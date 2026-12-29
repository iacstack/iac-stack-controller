---
title: Relatório HTML e aprovação nativa no Argo
weight: 20
aliases: ["/docs/tutorials/manual-approval/"]
---

Este tutorial opcional usa o formulário do Argo em um ambiente separado. Para revisar em texto e decidir pela CLI, siga o [EKS]({{< relref "/docs/eks-labs/s3" >}}).

**AWS sandbox · Requer configuração EKS e acesso ao Argo · Reserve 15–20 min para o exercício.**

## O que você vai testar

Crie um Security Group na VPC do laboratório. Você pode executar este cenário logo após o setup, sem executar o lab direto. Em relação ao apply direto, este cenário acrescenta o Plan Review em HTML e uma pausa no Argo para você decidir antes de criar o recurso. Não usa OPA.

## 1. Confira o EKS e o workflow

Conclua [Preparar o EKS para os laboratórios]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab). No diretório eks-lab com os arquivos renderizados, confira o contexto e leia o manifesto antes de enviá-lo.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-manual-aws-sg
cat rendered/manual-stack.yaml
```

Em `manual-stack.yaml`, `spec.workflowRef.name: manual-aws-sg` seleciona o alias registrado em `controller-values.yaml`. Em `spec.sourceRef`, a tag v4.13.0 identifica o módulo comunitário terraform-aws-modules/security-group/aws. HashiCorp mantém o provider hashicorp/aws. O runner resolve a revisão upstream e usa a raiz Terraform montada de `terraform/security-group/main.tf` para passar ao módulo o ID da VPC recebido em `spec.inputs.vpc_id` e fixar a versão do módulo.


![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-manual.pt-br.svg" >}})

### Onde está a pipeline deste cenário?

**Pedido:** [manual-stack.yaml]({{< site-asset "examples/eks-lab/manual-stack.yaml" >}}) · **Registro do alias:** [controller-values.yaml]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) · **Pipeline completa:** [manual.yaml]({{< site-asset "examples/eks-lab/workflows/manual.yaml" >}}).

Abra o `WorkflowTemplate` `iacstack-manual-aws-sg`. O fluxo é **Validate → Plan → Manual-Approval → Apply**. Quando o plano tem mudanças, `manual-approval` abre o formulário. A pessoa revisa o plano e escolhe Approve ou Reject. Não há OPA nesse cenário. A autorização técnica acontece após a aprovação e vincula o Apply ao plano que foi revisado.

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

No grafo, abra **Terraform-Plan → Artifacts → plan-review** e confirme a criação proposta. Abra **Logs → main** no mesmo nó para ver o diff completo. A decisão é sua no formulário **Manual-Approval**, que fica pausado enquanto você revisa.

A imagem abaixo mostra o Plan Review completo, renderizado a partir do HTML original de uma execução anterior no EKS. Use as etapas deste guia para o fluxo de aprovação atual.

[![Exemplo do Plan Review completo do fluxo manual]({{< site-asset "images/tutorials/manual-sg-plan-full.png" >}})]({{< site-asset "images/tutorials/manual-sg-plan-full.png" >}})

*Captura histórica do laboratório de Security Group. O rótulo PROD é ilustrativo. Use uma conta de teste.*

## 4. Rejeite o primeiro plano

Aguarde a pausa em **Manual-Approval**. Antes de decidir, consulte a AWS no terminal usado no setup. O retorno esperado é `[]`. Se o grupo já existir, pare e confira a conta, a VPC e as execuções anteriores do lab.

```bash
bash lab-aws.sh ec2 describe-security-groups \
  --filters "Name=vpc-id,Values=$(cat rendered/vpc-id)" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

Abra **Manual-Approval → Resume**, escolha **Reject** e confirme. Aguarde o término do Workflow. Confira `Blocked` com motivo `ApprovalRejected` na stack, **Terraform-Apply** pulado no Argo e `[]` novamente na AWS.

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
bash lab-aws.sh ec2 describe-security-groups \
  --filters "Name=vpc-id,Values=$(cat rendered/vpc-id)" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

## 5. Altere o formulário no mesmo EKS

Em `rendered/workflows/steps/manual.yaml`, encontre o documento `iacstack-manual-aws-sg-steps`, depois `spec.templates` → `approval` → input `Change-Ticket`. Altere apenas a `description`, por exemplo para `Lab sandbox: informe uma CHG de exemplo, como CHG0001234.` Mantenha o nome do campo e as regras de aprovação. Aplique o template atualizado:

```bash
kubectl apply --dry-run=server -k rendered &&
  kubectl apply -k rendered
```

Só depois de confirmar `ApprovalRejected` e `[]` na AWS, recrie a IaCStack para gerar uma nova tentativa. O lab usa `deletionPolicy: Retain`: excluir essa declaração não remove recursos da AWS. Mantenha o nome original da stack.

```bash
kubectl -n platform-system delete iacstack "$STACK" --wait=true &&
  kubectl apply -f rendered/manual-stack.yaml
```

Quando o controller agendar a nova tentativa, rode:

```bash
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

Abra esse novo Workflow no Argo, revise o Plan Review e o log completo do novo plano e procure a descrição que você alterou em **Manual-Approval → Resume**.

[![Campos de decisão, ticket e comentário]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 6. Aprove e confira o novo plano

Escolha **Approve**, informe uma CHG de exemplo, como `CHG0001234`, e um comentário de revisão. Confirme. O workflow valida esses campos depois da retomada. Aguarde a conclusão e repita as consultas da stack e da AWS do passo 4. O esperado é `Verified` e exatamente um Security Group chamado `iacstack-lab-manual-sg`.

Copie o `GroupId` retornado pela AWS. Se quiser confirmar exatamente esse recurso, faça a consulta pelo ID:

```bash
read -r -p "ID do Security Group: " SG_ID
bash lab-aws.sh ec2 describe-security-groups --group-ids "$SG_ID" \
  --query 'SecurityGroups[].[GroupId,GroupName,VpcId]' --output table
```

No mesmo YAML, siga o pedido e a resposta: `plan` passa o `intent` ao runner, onde `iacstack intent read` lê o pedido. `authorize` informa a rejeição ou solicita autorização. `apply` obtém a autorização, aplica o plano salvo e chama `iacstack result`. O Argo publica o output global `execution-result`; o alias em `controller-values.yaml` indica qual output o controller lê. Você mudou o formulário sem alterar esse contrato.

Próximo lab: [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-composable" >}}). Para mudar filtros, relatórios ou o formulário, veja [Personalizar o Argo Workflows]({{< relref "/docs/argo-customization" >}}). Para mudar como o resultado é publicado ou usar outro runner, veja a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}). [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}}).

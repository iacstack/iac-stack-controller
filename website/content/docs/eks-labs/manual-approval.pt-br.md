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

Em `manual-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` seleciona o alias registrado em `controller-values.yaml`. Em `spec.sourceRef`, a tag v4.13.0 identifica o módulo comunitário terraform-aws-modules/security-group/aws. HashiCorp mantém o provider hashicorp/aws. O runner resolve a revisão upstream e usa a raiz Terraform do ConfigMap em sg-workflow.yaml para passar ao módulo o ID da VPC recebido em `spec.inputs.vpc_id` e fixar a versão do módulo.

O campo `spec.inputs.policy_mode: manual` faz a policy retornar RequireApproval para essa criação. O template mantém a mesma sequência de plan e revisão e abre um gate.

![Fluxo de execução do Terraform]({{< site-asset "diagrams/workflow-manual.pt-br.svg" >}})

### Onde está a pipeline deste cenário?

**Pedido:** [manual-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/manual-stack.yaml) · **Registro do alias:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/controller-values.yaml#L21) · **Pipeline completa:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Compare o manifesto manual com o [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/direct-stack.yaml). Eles selecionam o mesmo WorkflowTemplate. O valor `policy_mode: manual` faz a política do SG encaminhar a criação para RequireApproval. Em `pipeline.steps`, procure `manual-approval`: a condição `when` decide se esse passo roda, e `template: approval` aponta para o formulário. Depois da retomada, `authorize` recebe Decision, Change-Ticket e Review-Comments antes de solicitar autorização.

**Siga o resultado até a stack.** O passo [authorize](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L442) pode encerrar uma negativa com `iacstack result --outcome Blocked` ou solicitar autorização para o plano. No passo [apply](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L536), o runner obtém o claim, aplica o plano salvo e registra `Verified` após a verificação. O alias mapeia a saída `execution-result` para o resultado que o controller lê.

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

## 4. Rejeite o primeiro plano

Aguarde a pausa em **Manual-Approval**. Antes de decidir, consulte a AWS no terminal usado no setup. O retorno esperado é `[]`. Se o grupo já existir, pare e confira a conta, a VPC e as execuções anteriores do lab.

```bash
aws ec2 describe-security-groups --region us-east-1 \
  --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

Abra **Manual-Approval → Resume**, escolha **Reject** e confirme. Aguarde o término do Workflow. Confira `Blocked` com motivo `ApprovalRejected` na stack, **Terraform-Apply** pulado no Argo e `[]` novamente na AWS.

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --region us-east-1 \
  --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

## 5. Altere o formulário no mesmo EKS

Em `rendered/sg-workflow.yaml`, encontre `spec.templates` → `approval` → input `Change-Ticket`. Altere apenas a `description`, por exemplo para `Lab sandbox: informe uma CHG de exemplo, como CHG0001234.` Mantenha o nome do campo e as regras de aprovação. Aplique o template atualizado:

```bash
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml &&
  kubectl apply -f rendered/sg-workflow.yaml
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

Abra esse novo Workflow no Argo, revise os relatórios de plano e política dele e procure a descrição que você alterou em **Manual-Approval → Resume**.

![Campos de decisão, ticket e comentário]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 6. Aprove e confira o novo plano

Escolha **Approve**, informe uma CHG de exemplo, como `CHG0001234`, e um comentário de revisão. Confirme. O workflow valida esses campos depois da retomada. Aguarde a conclusão e repita as consultas da stack e da AWS do passo 4. O esperado é `Verified` e exatamente um Security Group chamado `iacstack-lab-manual-sg`.

No mesmo YAML, siga o pedido e a resposta: `plan` passa o `intent` ao runner, onde `iacstack intent read` lê o pedido. `authorize` informa a rejeição ou solicita autorização. `apply` obtém a autorização, aplica o plano salvo e chama `iacstack result`. O Argo publica o output global `execution-result`; o alias em `controller-values.yaml` indica qual output o controller lê. Você mudou o formulário sem alterar esse contrato.

Próximo lab: [3. Governança com OPA]({{< relref "/docs/eks-labs/opa-governance" >}}). Para mudar filtros, relatórios ou o formulário, veja [Personalizar o Argo Workflows]({{< relref "/docs/argo-customization" >}}). Para mudar como o resultado é publicado ou usar outro runner, veja a [referência da CLI de execução]({{< relref "/docs/reference/execution-cli" >}}). [Encerrar o laboratório]({{< relref "/docs/eks-labs/cleanup" >}}).

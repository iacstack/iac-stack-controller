---
title: Decisões do OPA no EKS
archiveVersion: v0.8.5
weight: 30
aliases: ["/docs/tutorials/opa-governance/"]
---

**Laboratório histórico.** Mantenha as versões fixadas em conjunto. Para uma instalação nova, use o [Quickstart]({{< relref "/docs/getting-started" >}}).

**v0.8.5.** Comece em um lab novo e isolado. Os workflows usam o mesmo nome de stack e volume de state. Nunca troque o template de uma stack existente para fazer este exercício.

O runner baixa o módulo e a [política Rego](https://github.com/iacstack/iac-stack-controller/blob/8066f4d95788f123340573ea6a6625a5b0f03921/website/static/examples/consumer/policies/policy.rego) no mesmo commit. Ele classifica o plano salvo e entrega ao OPA apenas a operação, o código de saída, a contagem de exclusões e o modo de risco. O usuário pode acrescentar um veto (`policy: deny`). Ele não pode solicitar aprovação automática. Decisão desconhecida ou erro de avaliação interrompe o workflow.

O template faz o checkout e confere a revisão, o vínculo do state e o digest do plano salvo antes de confirmar a autorização de apply. Um plano normal sem alterações retorna `NoChanges`.

## 1. Prepare o lab

Há custos na AWS. Execute somente os passos 1 a 11 do [lab anterior EKS com PVC]({{< relref "/docs/eks-labs" >}}#setup). Mantenha o mesmo terminal e as credenciais. A role de sandbox, o SG, a VPC, o volume de state e a Pod Identity são os mesmos do cenário manual. Confira a conta e o endpoint novamente antes da instalação.

[opa-pvc.yaml](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/opa-pvc.yaml)

{{< lab-file "eks-lab/opa-pvc.yaml" >}}

[opa-pvc-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/opa-pvc-stack.yaml)

{{< lab-file "eks-lab/opa-pvc-stack.yaml" "open" >}}

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
STACK_TEMPLATE=iacstack-eks-opa-pvc
curl -fsSL "$LAB/opa-pvc.yaml" -o template.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" template.yaml > workflow.yaml
curl -fsSL "$LAB/opa-pvc-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat workflow.yaml stack.yaml
```

Confira a VPC e o template. Registre apenas o workflow escolhido.

```bash
kubectl apply -f workflow.yaml
kubectl -n argo-workflows get workflowtemplate "$STACK_TEMPLATE"
```

## 2. Envie a stack

Espere que `workflowRef.name` selecione `iacstack-eks-opa-pvc` pelo nome exato. Pare se o template não existir ou houver erro de permissão.

Confira [o acesso de revisão]({{< relref "/docs/eks-labs" >}}#reviewer) e volte à identidade de operador. Criar o SG exige aprovação. A política só classifica como automática a restauração isolada da tag `Purpose` sem dados desconhecidos. O IAM exige a tag original para autorizar alterações. Mantenha as tags do lab intactas. Uma decisão do OPA não concede permissões AWS. Recursos inesperados ou múltiplas alterações são bloqueados.

```bash
kubectl create -f stack.yaml
STACK_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
```

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step policy
```

Espere `RequireApproval`. Como revisor, [revise e aprove este plano exato]({{< relref "/docs/eks-labs" >}}#review) só depois de conferir o SG, a VPC e as regras. Depois volte aqui como operador. Em caso de rejeição, pule a verificação e siga a limpeza de criação rejeitada.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step plan
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

Espere `Verified` e um SG. Guarde em privado o ID, as tags e a VPC.

## 3. Confira o bloqueio

Como operador, adicione um veto explícito. Até um plano vazio fica bloqueado. Exija `PolicyDenied` e confira que o recurso permanece igual.

```bash
kubectl patch iacstack "$STACK" -n platform-system --type merge -p '{"spec":{"inputs":{"policy":"deny"}}}'
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.result.reason}'=PolicyDenied --timeout=10m
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step policy
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

## Limpeza

Use a sessão inicial do operador. Confirme o ID do grupo, a conta, a VPC e o encerramento da execução antes de solicitar a remoção. Mantenha o PVC e as permissões até a confirmação na AWS. `Retain` preserva o SG se você apagar apenas a stack.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.closure}')" = Confirmed
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

Remova o veto e solicite a destruição em uma só mudança. Revise o novo plano de destruição antes de aprovar.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack "$STACK" -n platform-system --type merge -p '{"spec":{"inputs":{"policy":null},"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

Como revisor, [aprove apenas a remoção exata]({{< relref "/docs/eks-labs" >}}#review). Pare em caso de rejeição. Volte como operador.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
```

Continue no [passo de confirmação da destruição]({{< relref "/docs/eks-labs" >}}#verify-destroy). Exija `Destroyed:Verified:Confirmed` e zero grupos antes de remover o state, revogar o acesso IAM temporário e desinstalar as releases do lab. Confira `STACK_TEMPLATE` deste exercício antes de remover o template.

A [composição avançada]({{< relref "/docs/eks-labs/opa-composable" >}}) usa outro lab e uma configuração de armazenamento própria.

---
title: Quickstart no EKS com aprovação manual
linkTitle: Quickstart EKS
description: Revise o plano no terminal e aprove a criação de um Security Group no EKS Auto Mode.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

Crie um Security Group com Terraform. Revise o plano no terminal antes de autorizar a mudança.

> **Prévia da v0.7.0.** Aguarde a homologação e a publicação do plugin, chart e runner. Use uma conta AWS descartável. O runner usa uma política EC2 restrita, pendente de validação no EKS. Há custos de AWS.

[Instale o plugin]({{< relref "/docs/getting-started/install-cli" >}}) e [prepare o sandbox]({{< relref "/docs/eks-labs/manual-setup" >}}). Mantenha o mesmo terminal Bash. O lab usa Pod Identity e armazenamento persistente no EBS. Quem puder ler o Workflow verá o texto de revisão.

## 1. Confira o destino

Confirme a conta e o cluster do sandbox. Pare em caso de erro ou divergência.

```bash
set -e
kubectl config current-context
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack version
```

## 2. Registre o workflow manual

Instale o controller com o alias `manual-aws-sg`. Dê ao runner acesso ao claim e registre o template e o volume de state de 1 Gi.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n "$NS" --create-namespace -f "$LAB/quickstart-values.yaml" --wait
kubectl apply -f "$LAB/quickstart-claim.yaml"
kubectl apply -f workflow.yaml
```

## 3. Solicite o grupo

[Confira o acesso do revisor]({{< relref "/docs/eks-labs/manual-setup" >}}#reviewer). Como operador, envie a stack e aguarde `Pending`.

```bash
kubectl create -f stack.yaml
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

## 4. Revise o plano pendente {#review}

Use a identidade do revisor. A CLI confere a revisão incluída no Workflow pelo Kubernetes. Guarde os dois IDs. Pare se a leitura ou a verificação do digest falhar.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n "$NS"
```

Na criação, espere apenas `iacstack-lab-manual-sg` na VPC escolhida e `1 to add, 0 to change, 0 to destroy`. Confira tags e regras. Valide os identificadores omitidos com os registros do preparo. Se preferir recusar, [rejeite o plano]({{< relref "/docs/eks-labs/manual-reject" >}}).

## 5. Aprove {#decision}

Registre uma `IaCStackApproval` em até uma hora. Se o gate mudar, refaça a revisão. O runner ainda precisa de autorização técnica e claim.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

## 6. Confira na AWS {#verified}

Aguarde `Verified` e confirme um único grupo na VPC esperada. Guarde o ID.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.finishedAt}' --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

## Limpeza {#cleanup}

[Destrua o grupo e remova as permissões do lab]({{< relref "/docs/eks-labs/manual-cleanup" >}}). Com `Retain`, excluir só a stack mantém o grupo na AWS.

[Diagnóstico]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}) · [Outros labs]({{< relref "/docs/labs" >}})

### Labs avançados {#como-ler-os-arquivos-do-lab}

[Backend e artefatos privados no S3]({{< relref "/docs/eks-labs/s3" >}}) · [Preparo separado para Direct, aprovação nativa e OPA]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#como-ler-os-arquivos-do-lab)

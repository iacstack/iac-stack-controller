---
title: Tekton · EKS / S3
description: Crie um Security Group sem regras com Terraform e use o S3 como backend do state.
weight: 17
---

**Candidata 0.8.0 · Tekton experimental.** Crie um Security Group sem regras com Terraform e use o S3 como backend do state.

Conclua o [preparo comum]({{< relref "/docs/getting-started/tekton-setup" >}}) para o perfil `s3` antes de começar. Use um repositório Git privado e uma pasta nova. Confira conta, região, VPC e bucket privado. Há custos. O PVC guarda o plano entre as tarefas.

## 1. Gere e versione a Pipeline

```bash
set -euo pipefail
kubectl config current-context
WF=tekton-sg EXEC=tekton-s3 STACK=manual-approval-security-group
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name "$WF" --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
git add -- "$WF"
git diff --cached -- "$WF"
```

Confira o digest da imagem, o SHA, a conta e o backend. O teste C09 é offline. Após revisar, registre só a Pipeline no cluster.

```bash
git commit -m "Register $WF" -- "$WF"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 2. Envie a intenção

O exemplo usa `Continuous`. A criação da stack já dispara o plano.

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$LAB/s3-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 3. Revise, aprove e confira

Siga a [aprovação do plano atual]({{< relref "/docs/getting-started/tekton-review" >}}). Espere uma criação e nenhuma outra ação. Após `Ready / Verified / Confirmed`, confira o alvo.

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,length(IpPermissions),length(IpPermissionsEgress),Tags]'
```

Exija um único grupo com zero regras de entrada e saída. Confira o [state e o teste opcional de drift]({{< relref "/docs/getting-started/tekton-drift" >}}). Finalize com a [limpeza do exemplo]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).

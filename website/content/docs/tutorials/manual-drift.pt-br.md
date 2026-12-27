---
title: Teste drift periódico com aprovação manual
description: Confira um plano sem mudanças, altere um campo fora do OpenTofu ou Terraform e revise a correção.
weight: 65
---

**Exercício opcional para a v0.8.0.** Faça o [quickstart Kind]({{< relref "/docs/getting-started/quickstart" >}}#verified) até a verificação ou [lab anterior EKS/PVC]({{< relref "/docs/eks-labs" >}}#verified) até a verificação. Aprove a criação e mantenha o terminal aberto. Use um laboratório isolado sem outros escritores. Pare diante de erros ou mudanças inesperadas. Na v0.6.0, editar a agenda pode iniciar GitOps ou cancelar uma execução em espera.

## 1. Confirme seu laboratório {#baseline}

**Somente Kind** — espere `kind-iacstack-manual` e `Hello from Kind`.

```bash
CTX=kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl config current-context
kubectl --context "$CTX" -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

**Somente EKS** — há custos. Mantenha o Pod Identity, a região e o PVC de state originais. Leia a revisão pelo Kubernetes. Compare contexto, conta e VPC com seus registros originais. Use o ID do grupo salvo na [verificação na AWS]({{< relref "/docs/eks-labs" >}}#verified).

```bash
export AWS_PAGER=""
NS=platform-system
test "$STACK" = manual-approval-security-group
CTX=$(kubectl config current-context)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
kubectl config current-context
aws sts get-caller-identity --query Account --output text
aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" \
  --query 'cluster.[arn,endpoint,resourcesVpcConfig.vpcId,status]'
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].GroupId' --output text)" = "${SG_ID:?}"
```

**Ambos** — confirme `Verified`, `Confirmed` e o UID do alvo. Anote a geração, a sequência da execução, a tentativa e o hash. Comece com uma stack Continuous sem suspensão, pedidos pendentes, intervalo ou Cron.

```bash
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack status "$STACK" -n "$NS"
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o custom-columns=UID:.metadata.uid,GEN:.metadata.generation,SEEN:.status.observedGeneration,HASH:.status.execution.intentHash
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o jsonpath='{.spec.reconciliation}{"\n"}{.status.capabilities}{"\n"}'
```

Exija `GEN` igual a `SEEN`, `managedApproval: true`, `reviewDigest: true` e `ControllerClaimV1`. A capacidade `check` desativada se refere a pedidos separados de leitura. Um `DriftCheck` agendado ainda pode executar o workflow completo com aprovação antes do apply.

## 2. Ative o intervalo e confira uma execução sem mudanças

Use dois minutos apenas neste laboratório. O intervalo conta a partir do último encerramento, então a checagem pode estar vencida. A alteração deve preservar o hash e evitar uma nova execução `GitOps`.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"2m"}}}'
kubectl iacstack status "$STACK" -n "$NS"
```

Aguarde a primeira execução agendada. Confira `DriftCheck`, `Interval` e `NoChanges` sem aprovação ou claim. Se aparecer outro gatilho, investigue antes de editar o recurso.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.trigger}'=DriftCheck --timeout=4m
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" \
  -o custom-columns=TRIGGER:.status.execution.trigger,SCHEDULE:.status.execution.triggerSchedule,RESULT:.status.execution.reason
```

## 3. Altere um campo fora da stack

Faça isso antes do próximo intervalo. Escolha somente o bloco do seu laboratório.

**Somente Kind** — mude a mensagem e preserve a declaração da stack.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n iacstack-quickstart patch serviceaccount hello-stack \
  --type merge -p '{"metadata":{"annotations":{"message":"Drift lab"}}}'
```

**Somente EKS** — confirme o proprietário, a VPC e o grupo `iacstack-lab-manual-sg`. Espere as tags `Project=iacstack-lab` e `Purpose=aws-sg-validation`. Nunca altere ou remova essas tags de autorização. Adicione somente `IaCStackDriftLab` neste exercício. Pare se `IaCStackDriftLab` já existir.

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "${SG_ID:?}" \
  --query 'SecurityGroups[].{Account:OwnerId,VPC:VpcId,Name:GroupName,Tags:Tags}'
```

Adicione uma tag descartável. Preserve todas as regras de rede.

```bash
test "$STACK" = manual-approval-security-group &&
test "$(aws sts get-caller-identity --query Account --output text)" = "${AWS_ACCOUNT_ID:?}" &&
  aws ec2 create-tags --region "$AWS_REGION" --resources "${SG_ID:?}" \
    --tags Key=IaCStackDriftLab,Value=out-of-band
```

## 4. Desative a agenda com a aprovação pendente

Aguarde um novo `DriftCheck`. Anote em privado a sequência, o UID do workflow, o ID do plano e o digest da prévia. Pare se o apply já começou ou outra operação está em espera.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=7m
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
```

Remova apenas o intervalo. Repita as leituras até `GEN` coincidir com `SEEN`. Espere a mesma execução pendente, o mesmo plano e digest. A mudança impede novos disparos e mantém a decisão em aberto.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null}}}'
kubectl -n "$NS" get iacstack "$STACK" -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 5. Decida e verifique

Confira as etapas e os logs do plano. Use o nome exato exibido por `steps`.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

Revise o novo plano antes de decidir. Respeite eventuais janelas de remediação. Após a aprovação, o apply ainda depende de autorização do controller e claim do runner.

**Kind** — repita a [revisão e decisão]({{< relref "/docs/getting-started/quickstart" >}}#review) apenas para restaurar a mensagem. Após o encerramento espere `Hello from Kind` se aprovar ou `Drift lab` se rejeitar.

```bash
kubectl --context kind-iacstack-manual -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

**EKS** — repita a [revisão]({{< relref "/docs/eks-labs" >}}#review) e a [decisão]({{< relref "/docs/eks-labs" >}}#decision) apenas para remover a tag de teste. Verifique o mesmo ID de grupo. A tag deve desaparecer se aprovar e permanecer se rejeitar.

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "${SG_ID:?}" \
  --query "SecurityGroups[].{ID:GroupId,LabTag:Tags[?Key=='IaCStackDriftLab']}"
```

**Ambos** — repita `kubectl iacstack status "$STACK" -n "$NS"` após dois minutos. Espere `Confirmed`, `Verified` ou `ApprovalRejected` conforme a decisão e nenhuma execução adicional. Investigue resultados incertos antes de tentar novamente. Faça a [limpeza do Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) ou a [limpeza do EKS]({{< relref "/docs/eks-labs" >}}#cleanup). `Retain` preserva o grupo na AWS. Revise separadamente o plano de destroy.

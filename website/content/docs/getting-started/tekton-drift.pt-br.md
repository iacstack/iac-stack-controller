---
title: Tekton · state e drift no EKS
description: Verifique o backend S3 e a convergência de uma tag no grupo isolado.
weight: 20
---

Retome o [Quickstart EKS/S3]({{< relref "/docs/getting-started/tekton-eks" >}}). A chave do backend deriva do namespace e UID da stack. No kit v1 use a codificação JSON compacta. Confira a versão, a criptografia e a ausência de lock após o encerramento.

## Valide o state no S3 {#tekton-state}

```bash
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
KEY=$(jq -cjn --arg ns platform-system --arg id "$STACK_UID" '[$ns,$id]' | sha256sum | cut -c1-64)
STATE="states/tekton-qs/$KEY/terraform.tfstate"
aws s3api head-object --bucket "$BUCKET" --key "$STATE" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query '[VersionId,ServerSideEncryption]'
aws s3api list-objects-v2 --no-paginate --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --prefix "$STATE.tflock" --query KeyCount
```

O último comando deve retornar zero. Não remova um lock ativo.

## Teste opcional em conta de laboratório {#tekton-drift-test}

Use apenas o ID `SG_ID` registrado na criação. Confirme a conta, a VPC, as tags, zero regras e zero interfaces. Se outro operador estiver usando o alvo ou houver uma janela ou agendamento existente, pare. O único desvio permitido neste exemplo é a tag `Name`.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "$SG_ID" |
  jq -e --arg v "$VPC_ID" --arg a "$AWS_ACCOUNT_ID" '.SecurityGroups[0] |
    .OwnerId==$a and .VpcId==$v and .GroupName=="iacstack-lab-manual-sg" and
    .IpPermissions==[] and .IpPermissionsEgress==[] and
    (.Tags|from_entries|.Name=="iacstack-lab-manual-sg" and
    .Project=="iacstack-lab" and .Purpose=="aws-sg-validation")'
test "$(aws ec2 describe-network-interfaces --region "$AWS_REGION" \
  --filters "Name=group-id,Values=$SG_ID" --query 'length(NetworkInterfaces)' --output text)" = 0
aws ec2 create-tags --region "$AWS_REGION" --resources "$SG_ID" --tags Key=Name,Value=iacstack-lab-manual-sg-drift
kubectl -n platform-system patch iacstack manual-approval-security-group --type=merge \
  -p '{"spec":{"reconciliation":{"mode":"Continuous","driftCheckMode":"Reconcile","driftCheckInterval":"1m"}}}'
kubectl -n platform-system wait "iacstack/manual-approval-security-group" --for=jsonpath='{.status.driftPending}'=true --timeout=5m
kubectl iacstack status manual-approval-security-group -n platform-system
kubectl get iacstack manual-approval-security-group -n platform-system -o json |
  jq '.status | {lastDriftTime,driftPending,execution:(.execution | {trigger,drift,approvalState})}'
```

Confira `DriftCheck`, `execution.drift=true`, `driftPending=true`, `lastDriftTime` e aprovação pendente. Em `Waiting`, a condição transitória `DriftDetected` pode já estar falsa e `driftObservation.state` ainda pode indicar `Unknown`. Confirme a tag alterada na AWS e [revise a única atualização]({{< relref "/docs/getting-started/tekton-review" >}}#review). Após `Verified`, exija a tag original no mesmo ID, `InSync` e nova execução periódica com `NoChanges`, sem apply. O intervalo conta a partir do fim da execução anterior. Esta prova ocorre sem janela de manutenção.

```bash
kubectl -n platform-system wait "iacstack/manual-approval-security-group" --for=jsonpath='{.status.execution.reason}'=NoChanges --timeout=5m
kubectl iacstack history manual-approval-security-group -n platform-system
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "$SG_ID" --query 'SecurityGroups[0].Tags'
kubectl -n platform-system patch iacstack manual-approval-security-group --type=json \
  -p '[{"op":"test","path":"/spec/reconciliation/driftCheckInterval","value":"1m"},{"op":"remove","path":"/spec/reconciliation/driftCheckInterval"}]'
```

Volte à [limpeza do exemplo]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).

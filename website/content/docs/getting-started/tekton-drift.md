---
title: Tekton · state and drift on EKS
description: Verify the S3 backend and one tag on the isolated security group.
weight: 20
---

Resume the [EKS/S3 quickstart]({{< relref "/docs/getting-started/tekton-eks" >}}). The backend key derives from the stack namespace and UID. The v1 kit uses compact JSON encoding. Verify the version, encryption and absence of a lock after completion.

## Verify the S3 state {#tekton-state}

```bash
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
KEY=$(jq -cjn --arg ns platform-system --arg id "$STACK_UID" '[$ns,$id]' | sha256sum | cut -c1-64)
STATE="states/tekton-qs/$KEY/terraform.tfstate"
aws s3api head-object --bucket "$BUCKET" --key "$STATE" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query '[VersionId,ServerSideEncryption]'
aws s3api list-objects-v2 --no-paginate --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --prefix "$STATE.tflock" --query KeyCount
```

The last command must return zero. Never remove an active lock.

## Optional isolated lab test {#tekton-drift-test}

Use only the `SG_ID` recorded at creation. Verify account, VPC, tags, zero rules and zero attached interfaces. Stop if another operator is using the target or a schedule or window is already configured. The only change for this example is the `Name` tag.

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

Check `DriftCheck`, `execution.drift=true`, `driftPending=true`, `lastDriftTime` and pending approval. During `Waiting`, the transient `DriftDetected` condition may already be false and `driftObservation.state` may still be `Unknown`. Check the changed tag in AWS and [review the single update]({{< relref "/docs/getting-started/tekton-review" >}}#review). After `Verified` require the original tag on the same ID, `InSync` and another periodic execution with `NoChanges` and no apply. The interval starts at the end of the previous execution. This scenario has no maintenance window.

```bash
kubectl -n platform-system wait "iacstack/manual-approval-security-group" --for=jsonpath='{.status.execution.reason}'=NoChanges --timeout=5m
kubectl iacstack history manual-approval-security-group -n platform-system
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "$SG_ID" --query 'SecurityGroups[0].Tags'
kubectl -n platform-system patch iacstack manual-approval-security-group --type=json \
  -p '[{"op":"test","path":"/spec/reconciliation/driftCheckInterval","value":"1m"},{"op":"remove","path":"/spec/reconciliation/driftCheckInterval"}]'
```

Return to [example cleanup]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).

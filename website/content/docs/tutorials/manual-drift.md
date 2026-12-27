---
title: Test periodic drift with manual approval
description: Check a clean plan, change one field outside OpenTofu or Terraform and review its repair.
weight: 65
---

**Optional exercise for v0.8.0.** Start with the [Kind quickstart]({{< relref "/docs/getting-started/quickstart" >}}#verified) through verification or [legacy EKS/PVC lab]({{< relref "/docs/eks-labs" >}}#verified) through verification. Approve creation and keep that terminal open. Use an isolated lab with no other writers. Stop on errors or unexpected changes. On v0.6.0 a schedule edit can trigger GitOps or cancel a waiting run.

## 1. Confirm your lab {#baseline}

**Kind only** — expect `kind-iacstack-manual` and `Hello from Kind`.

```bash
CTX=kind-iacstack-manual
NS=platform-system
STACK=hello-stack
kubectl config current-context
kubectl --context "$CTX" -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

**EKS only** — charges apply. Keep the quickstart Pod Identity, region and original state PVC. Read the review through Kubernetes. Compare the context, account and VPC against your original records. Keep the group ID saved in [AWS verification]({{< relref "/docs/eks-labs" >}}#verified).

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

**Both labs** — confirm `Verified`, `Confirmed` and the target UID. Record the generation, execution sequence, attempt and hash. Start with a Continuous stack without suspension, pending requests, interval or Cron.

```bash
test "$(kubectl config current-context)" = "$CTX" &&
  kubectl iacstack status "$STACK" -n "$NS"
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o custom-columns=UID:.metadata.uid,GEN:.metadata.generation,SEEN:.status.observedGeneration,HASH:.status.execution.intentHash
kubectl --context "$CTX" -n "$NS" get iacstack "$STACK" \
  -o jsonpath='{.spec.reconciliation}{"\n"}{.status.capabilities}{"\n"}'
```

Require `GEN` equal to `SEEN`, `managedApproval: true`, `reviewDigest: true` and `ControllerClaimV1`. A false `check` capability concerns separate read-only requests. A scheduled `DriftCheck` can still run the full workflow with approval before apply.

## 2. Enable the interval and check a clean run

Use two minutes only in this lab. The interval starts at the previous finish, so a check can already be due. Changing it should preserve the hash and avoid a new `GitOps` execution.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":"2m"}}}'
kubectl iacstack status "$STACK" -n "$NS"
```

Wait for the first scheduled run. Verify `DriftCheck`, `Interval` and `NoChanges` without approval or claim. If another trigger appears, investigate before editing the resource.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.trigger}'=DriftCheck --timeout=4m
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" \
  -o custom-columns=TRIGGER:.status.execution.trigger,SCHEDULE:.status.execution.triggerSchedule,RESULT:.status.execution.reason
```

## 3. Change one field outside the stack

Do this before the next interval. Choose only the block for your lab.

**Kind only** — change the message while leaving the stack untouched.

```bash
test "$(kubectl config current-context)" = kind-iacstack-manual &&
kubectl --context kind-iacstack-manual -n iacstack-quickstart patch serviceaccount hello-stack \
  --type merge -p '{"metadata":{"annotations":{"message":"Drift lab"}}}'
```

**EKS only** — verify the exact owner, VPC and group `iacstack-lab-manual-sg`. Expect tags `Project=iacstack-lab` and `Purpose=aws-sg-validation`. Never change or remove either access tag. Only add `IaCStackDriftLab` for this exercise. Stop if `IaCStackDriftLab` already exists.

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "${SG_ID:?}" \
  --query 'SecurityGroups[].{Account:OwnerId,VPC:VpcId,Name:GroupName,Tags:Tags}'
```

Add one disposable tag. Leave all network rules intact.

```bash
test "$STACK" = manual-approval-security-group &&
test "$(aws sts get-caller-identity --query Account --output text)" = "${AWS_ACCOUNT_ID:?}" &&
  aws ec2 create-tags --region "$AWS_REGION" --resources "${SG_ID:?}" \
    --tags Key=IaCStackDriftLab,Value=out-of-band
```

## 4. Disable the schedule while approval is pending

Wait for a new `DriftCheck`. Save the sequence, workflow UID, plan ID and preview digest privately. Stop if the workflow is already applying or a different operation is waiting.

```bash
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=7m
kubectl iacstack status "$STACK" -n "$NS"
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
```

Remove only the interval. Repeat the reads until `GEN` matches `SEEN`. Expect the same pending execution, plan and digest. The schedule change stops future launches and leaves this decision open.

```bash
kubectl --context "$CTX" -n "$NS" patch iacstack "$STACK" --type merge \
  -p '{"spec":{"reconciliation":{"driftCheckInterval":null}}}'
kubectl -n "$NS" get iacstack "$STACK" -o custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration
kubectl -n "$NS" get iacstack "$STACK" -o jsonpath='{.status.execution.approval}{"\n"}'
kubectl iacstack status "$STACK" -n "$NS"
```

## 5. Decide and verify

Check the steps and plan logs. Use the exact step name shown by `steps`.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

Review the new plan before deciding. Respect any remediation window. Approval still requires controller authorization and a runner claim before apply.

**Kind** — repeat [review and decision]({{< relref "/docs/getting-started/quickstart" >}}#review) for message restoration alone. After completion expect `Hello from Kind` on approval or `Drift lab` on rejection.

```bash
kubectl --context kind-iacstack-manual -n iacstack-quickstart get serviceaccount hello-stack \
  -o jsonpath='{.metadata.annotations.message}{"\n"}'
```

**EKS** — repeat [review]({{< relref "/docs/eks-labs" >}}#review) and [decision]({{< relref "/docs/eks-labs" >}}#decision) for removal of the test tag alone. Verify the same group ID. The tag should disappear on approval and remain on rejection.

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "${SG_ID:?}" \
  --query "SecurityGroups[].{ID:GroupId,LabTag:Tags[?Key=='IaCStackDriftLab']}"
```

**Both labs** — run `kubectl iacstack status "$STACK" -n "$NS"` again after two minutes. Expect `Confirmed`, `Verified` or `ApprovalRejected` as appropriate and no further execution. Investigate uncertain outcomes before retrying. Finish with [Kind cleanup]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS cleanup]({{< relref "/docs/eks-labs" >}}#cleanup). `Retain` leaves the AWS group in place. Review its destroy plan separately.

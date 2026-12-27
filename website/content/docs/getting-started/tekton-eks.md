---
title: Tekton Quickstart · EKS with S3
description: Create one security group without rules using Terraform and store its state in S3.
weight: 17
---

**v0.8.0 · Tekton Pipelines** Create one security group without rules using Terraform and store its state in S3.

## 1–2. Check the environment and prepare the platform

Complete the [shared setup]({{< relref "/docs/getting-started/tekton-setup" >}}) for the `s3` profile. Start in a private Git repository with a fresh output directory. Check the account, region, VPC and private bucket. Charges apply. The PVC carries the plan across tasks.

## 3. Generate, validate and register the Pipeline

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

Check the image digest, commit, account and backend. C09 runs offline. After review, register only the Pipeline on the cluster.

```bash
git commit -m "Register $WF" -- "$WF"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Submit the stack intent

The example uses `Continuous`. Creating the stack starts the plan.

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$LAB/s3-stack.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system --verbose
```

## 5. Review and approve the plan

Follow the [current plan review]({{< relref "/docs/getting-started/tekton-review" >}}). Expect one create and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 6. Verify the execution and resource

```bash
aws ec2 describe-security-groups --region "$AWS_REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,length(IpPermissions),length(IpPermissionsEgress),Tags]'
```

Require one group with zero inbound and outbound rules. Check the [state and optional drift test]({{< relref "/docs/getting-started/tekton-drift" >}}).

## 7. Optional drift, destroy and cleanup

Request a new destruction plan, review it and approve only after verifying the target. Finish with [example cleanup]({{< relref "/docs/getting-started/tekton-review" >}}#cleanup).

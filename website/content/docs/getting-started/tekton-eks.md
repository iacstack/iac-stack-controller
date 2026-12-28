---
title: Tekton Quickstart · EKS with S3
description: Create one security group without rules using Terraform and store its state in S3.
weight: 17
---

**v0.8.5 · Tekton Pipelines** Create one security group without rules using Terraform and store its state in S3.

Use one empty directory in Bash on Linux/WSL amd64 with kubectl, Helm 3+, curl, sed, jq, unzip and sha256sum. Stop on error. Have the platform’s **HTTPS kit URL, commit SHA and extended runner image digest** ready. The base runner lacks Python 3 and kubectl. This path runs without Argo.

Use AWS CLI v2 in a sandbox with EKS Pod Identity, a dedicated private encrypted versioned bucket and a temporary IAM role. AWS charges apply. The plan uses a PVC. Terraform stores state in S3.

## 1. Check the cluster and CLI

Start with kubectl connected to EKS and AWS CLI configured for the sandbox and `AWS_REGION`. The platform supplies the [kit and runner]({{< relref "/docs/getting-started/tekton-setup" >}}#tekton-kit), Pod Identity for `tekton-s3/qs-s3` and a ReadWriteOnce StorageClass. Reserve `iacstack-lab-manual-sg` in the VPC.

```bash
set -euo pipefail
umask 077
CTX=$(kubectl config current-context)
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
read -rp 'VPC ID: ' VPC_ID
read -rp 'S3 bucket: ' BUCKET
read -rp 'StorageClass: ' SC
PROFILE=s3
```

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Install the v0.8.5 plugin" >}}

## 2. Install Tekton and the controller

Use the installation blocks only for components missing from this isolated lab. If the platform already provides the matching controller profile, runner account, RBAC and PVCs, run the input checks and skip profile installation.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Install Tekton Pipelines 1.18.0 on a fresh cluster" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Install the controller, permissions and volumes on a fresh cluster" >}}

If needed, the operator [configures the role]({{< relref "/docs/getting-started/tekton-setup" >}}#tekton-s3-prereqs) using the cluster name `EKS_CLUSTER` and its ARN `ARN`.

## 3. Generate, validate and register the Pipeline

The expandable YAML is illustrative. Generate `workflow.yaml` with your values and inspect that file before applying it.

{{< lab-file "tekton-lab/eks-pipeline-example.yaml" >}}

```bash
WF=tekton-sg EXEC=tekton-s3 STACK=manual-approval-security-group
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name "$WF" --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output "$WF"
kubectl iacstack contract validate "$WF/workflow.yaml"
kubectl iacstack contract test "$WF/workflow.yaml" --case C09
cat "$WF/workflow.yaml"
```

Check the image digest, commit, account and backend. C09 runs offline. After review, register only the Pipeline on the cluster.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n "$EXEC" apply -f "$WF/workflow.yaml"
kubectl iacstack workflows describe "$WF" --engine tekton -n "$EXEC"
```

## 4. Submit the stack intent

The example uses `Continuous`. Creating the stack starts the plan.

Check the rendered intent before creating it. Its `workflowRef.name` must match `$WF` and its source must use the reviewed kit commit.

{{< lab-file "tekton-lab/s3-stack.yaml" >}}

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Create the stack and check its initial status. The PipelineRun will pause at a CustomRun for your decision.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system auth can-i create iacstackapprovals.iacstack.io
kubectl create -f "$SESSION/stack.yaml"
kubectl iacstack status "$STACK" -n platform-system
```

## 5. Review and approve the plan

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Expect one creation and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 6. Verify the resource {#verified}

```bash
SG_ID=$(aws ec2 describe-security-groups --region "$AWS_REGION" \
  --filters "Name=vpc-id,Values=$VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].GroupId' --output text)
[[ "$SG_ID" =~ ^sg-[a-f0-9]+$ ]]
aws ec2 describe-security-groups --region "$AWS_REGION" --group-ids "$SG_ID" \
  --query 'SecurityGroups[].[GroupId,VpcId,length(IpPermissions),length(IpPermissionsEgress),Tags]'
```

Require one group with zero inbound and outbound rules. Check the state and optional drift test below.

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-state" "tekton-drift-test" >}}

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-drift-test" "" "Optional · repair one changed tag" >}}

## 7. Destroy the resource and clean up

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

After checking state and locks, have the platform remove the temporary Pod Identity association and role. Retain the versioned bucket unless the storage owner approves its removal.

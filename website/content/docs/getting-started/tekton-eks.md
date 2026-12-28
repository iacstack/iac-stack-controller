---
title: Tekton Quickstart · EKS with S3
description: Create one security group without rules using Terraform and store its state in S3.
weight: 17
---

{{< engine-tabs "1" "eks" >}}

Create a security group without rules using Terraform. Follow one engine throughout. Start with kubectl connected to EKS, AWS CLI v2 configured for the sandbox and `AWS_REGION` set. Use Bash on Linux or WSL with Helm 3+, curl, sed, jq, unzip and sha256sum. AWS charges apply.

Use a private, encrypted, versioned bucket with a new state key. Reserve the name `iacstack-lab-manual-sg` in the lab VPC.

The platform supplies the [kit and runner]({{< relref "/docs/getting-started/tekton-setup" >}}#tekton-kit), Pod Identity for `tekton-s3/qs-s3` and a ReadWriteOnce StorageClass. The kit requires an HTTPS URL and commit SHA. Use an extended runner pinned by digest with Python 3 and kubectl. The plan uses a PVC.

## 1. Install the kubectl iacstack plugin {#plugin-download}

{{< plugin-install >}}

## 2. Install the workflow engine {#step-2}

{{< engine-tabs "2" "eks" >}}

Use one Bash session. Stop on errors.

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

Use the installation blocks only for components missing from this isolated lab. If the platform already provides the matching controller profile, runner account, RBAC and PVCs, run the input checks and skip profile installation.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

## 3. Install the IaC Stack Controller {#step-3}

{{< engine-tabs "3" "eks" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" >}}

If needed, the operator [configures the role]({{< relref "/docs/getting-started/tekton-setup" >}}#tekton-s3-prereqs) using the cluster name `EKS_CLUSTER` and its ARN `ARN`.

## 4. Generate, validate and register the Pipeline {#step-4}

{{< engine-tabs "4" "eks" >}}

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

## 5. Submit the stack intent {#step-5}

{{< engine-tabs "5" "eks" >}}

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

## 6. Review and approve the plan {#step-6}

{{< engine-tabs "6" "eks" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "review" "cleanup" >}}

Expect one creation and no other action. After `Ready / Verified / Confirmed`, verify the target.

## 7. Verify the resource {#verified}

{{< engine-tabs "7" "eks" >}}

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

## 8. Destroy the resource and clean up {#step-8}

{{< engine-tabs "8" "eks" >}}

{{< quickstart-section "/docs/getting-started/tekton-review" "cleanup" "tekton-kind-cleanup" >}}

After checking state and locks, have the platform remove the temporary Pod Identity association and role. Retain the versioned bucket unless the storage owner approves its removal.

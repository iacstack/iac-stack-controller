---
title: Tekton Quickstart · EKS with S3
description: Create one security group without rules using Terraform and store its state in S3.
weight: 17
---

**v0.8.5 · Tekton Pipelines** Create one security group without rules using Terraform and store its state in S3.

Use one private, empty directory in Bash on Linux/WSL amd64. Keep this shell open and stop on errors. Use kubectl, Helm 3+, curl, jq, unzip and sha256sum.

Use sed, a reviewed HTTPS kit commit and a compatible extended 0.8.5 runner digest with Git, Python 3, kubectl and iacstack. The base image alone is insufficient.

Use a dedicated AWS sandbox with kubectl already connected to EKS, AWS CLI v2 authenticated and `AWS_REGION` set to the cluster region. Confirm the account and VPC. Reserve the name `iacstack-lab-manual-sg` in that VPC and fresh state. AWS charges apply.

Use a dynamic RWO StorageClass on Linux amd64 nodes.

Reserve `tekton-s3/qs-s3`, a private encrypted versioned bucket and Pod Identity with session tags for state. The plan needs a PVC.

## 1. Prepare the session

{{< quickstart-section "/docs/getting-started/install-cli" "plugin-download" "plugin-related" "Install the CLI if missing · v0.8.5" >}}

```bash
set -euo pipefail
umask 077
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
CTX=$(kubectl config current-context)
PROFILE=s3
read -rp 'StorageClass: ' SC
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
read -rp 'EKS: ' EKS_CLUSTER
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
```

Enter a dedicated bucket, or skip this prompt and create one below.

```bash
read -rp 'Bucket S3: ' BUCKET
```

{{< quickstart-extra "Operator · create the bucket" >}}

```bash
LAB_ID=$(date +%s)
BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --query Status --output text
aws s3api get-public-access-block --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
aws s3api get-bucket-encryption --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query 'ServerSideEncryptionConfiguration.Rules[].ApplyServerSideEncryptionByDefault.SSEAlgorithm'
```

{{< /quickstart-extra >}}

## 2. Install Tekton and the controller

Use the existing platform profile if it matches. For a new cluster complete the installation panels in order. Keep the Controller and stacks in `platform-system`.

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-kit" "tekton-install" "Prepare the kit and extended runner" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-install" "tekton-pin" "Install Tekton Pipelines 1.18.0" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-pin" "tekton-profile" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-profile" "tekton-s3-prereqs" "Install Controller, permissions and PVCs" >}}

{{< lab-file "tekton-lab/s3-values.yaml" >}}

{{< lab-file "tekton-lab/s3-prereqs.yaml" >}}

{{< quickstart-section "/docs/getting-started/tekton-setup" "tekton-s3-prereqs" "" "Operator · new temporary IAM role and Pod Identity" >}}

If using a prepared profile, check its runner identity, permissions and storage before continuing.

Confirm that only this lab owns the target name and state.

## 3. Generate, validate and register the Pipeline

The expandable YAML is illustrative. Generate `workflow.yaml` with your values and inspect that file before applying it.

{{< lab-file "tekton-lab/eks-pipeline-example.yaml" >}}

```bash
kubectl iacstack generate workflow --engine tekton --tool terraform \
  --name tekton-sg --preset manual-approval --service-account qs-s3 \
  --backend s3 --region "$AWS_REGION" --bucket "$BUCKET" --state-prefix states/tekton-qs \
  --scripts-repository "$KIT_URL" --scripts-path workflow --scripts-revision "$KIT_SHA" \
  --runner-image "$RUNNER_IMAGE" --output tekton-sg
kubectl iacstack contract validate "tekton-sg/workflow.yaml"
cat "tekton-sg/workflow.yaml"
```

Inspect the image digest, source revision, account and backend. Register the reviewed Pipeline.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n tekton-s3 create -f "tekton-sg/workflow.yaml"
```

## 4. Submit the stack intent

The example uses `Continuous`. Creating the stack starts the plan.

Check the rendered intent before creating it. Its `workflowRef.name` must match `tekton-sg` and its source must use the reviewed kit commit.

{{< lab-file "tekton-lab/s3-stack.yaml" >}}

```bash
sed -e "s/KIT_SHA/$KIT_SHA/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_VPC_ID/$VPC_ID/g" \
  "$SESSION/intent.yaml" > "$SESSION/stack.yaml"
cat "$SESSION/stack.yaml"
```

Create the stack and check its initial status. The PipelineRun will pause at a CustomRun for your decision.

```bash
STACK_UID=$(kubectl create -f "$SESSION/stack.yaml" -o jsonpath='{.metadata.uid}')
```

{{< quickstart-extra "Check Pod Identity on the new runner pods" >}}

Check the current PipelineRun after its pods start. Stop if the service account or injected variables are missing.

```bash
RUN=$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.status.execution.workflow}')
test -n "$RUN"
kubectl -n tekton-s3 get pods -l "tekton.dev/pipelineRun=$RUN" -o json |
  jq -e '[.items[].spec | select(.serviceAccountName=="qs-s3") | .containers[] | select(.name|startswith("step-"))] |
    length>0 and all(.[]; [.env[]?.name] | contains(["AWS_CONTAINER_CREDENTIALS_FULL_URI","AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"]))'
```

{{< /quickstart-extra >}}

## 5. Review the pending plan {#review}

```bash
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=5m
read -r WORKFLOW_UID PLAN_ID < <(kubectl -n platform-system get iacstack manual-approval-security-group -o json |
  jq -er --arg u "$STACK_UID" 'select(.metadata.uid==$u) | .status.execution | select(.approval.pending and .workflowUID==.approval.workflowUID) | [.workflowUID,.approval.planID] | @tsv')
test -n "$WORKFLOW_UID" && test -n "$PLAN_ID" || exit 1
kubectl iacstack plan manual-approval-security-group -n platform-system
```

Check the operation, target and revisions. Require one create, one delete for destroy or only the expected tag update for drift. The CustomRun waits for your decision.

### Decide once {#decision}

Approve only what you reviewed. To decline, use `reject` instead and stop. If the context or IDs change, restart the review. Technical authorization and the runner claim still apply.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$STACK_UID:$WORKFLOW_UID:$PLAN_ID" = "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}:{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve manual-approval-security-group -n platform-system --plan-id "$PLAN_ID"
kubectl -n platform-system wait iacstack/manual-approval-security-group --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n platform-system get iacstack manual-approval-security-group -o json |
  jq -e --arg w "$WORKFLOW_UID" '.status.execution | select(.workflowUID==$w and .reason=="Verified" and .closure=="Confirmed") | {result,reason,closure}'
```

Require `Ready` on creation or `Destroyed` on removal, with `Verified / Confirmed`. Stop on any other result.

## 6. Verify the resource {#verified}

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
GROUP=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --output json)
SG_ID=$(jq -er '.SecurityGroups | select(length==1) | .[0] |
  select(.IpPermissions==[] and .IpPermissionsEgress==[]) | .GroupId' <<<"$GROUP")
jq '.SecurityGroups[] | {GroupId,VpcId,Tags}' <<<"$GROUP"
```

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-state" "tekton-drift-test" >}}

{{< quickstart-section "/docs/getting-started/tekton-drift" "tekton-drift-test" "" "Optional · repair one changed tag" >}}

## 7. Destroy and clean up {#cleanup}

Stop any test timer. Retain leaves resources behind if you delete the stack first.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(aws ec2 describe-security-groups --group-ids "$SG_ID" --query 'SecurityGroups[0].VpcId' --output text)" = "$VPC_ID"
kubectl -n platform-system patch iacstack manual-approval-security-group --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Repeat [step 5](#review) with **new IDs** for this deletion only. Require Destroyed, Verified and Confirmed. Keep all evidence if uncertain.

```bash
test "$(kubectl config current-context)" = "$CTX"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl -n platform-system get iacstack manual-approval-security-group -o jsonpath='{.status.execution.result}:{.status.execution.workflowUID}')" = "Destroyed:$WORKFLOW_UID"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG_ID" --query 'length(SecurityGroups)' --output text)" = 0
test "$(aws s3api list-objects-v2 --bucket "$BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" --prefix "$STATE.tflock" --query KeyCount --output text)" = 0
kubectl -n platform-system delete iacstack manual-approval-security-group
kubectl -n tekton-s3 delete pipeline tekton-sg
```

The platform removes only dedicated runs, reviews, permissions and volumes after checking ownership and locks. Preserve shared resources.
Keep the versioned bucket under retention policy. The operator revokes temporary access after checking ownership.

{{< quickstart-extra "Only for the role created above" >}}

```bash
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-state
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam delete-role --role-name "$ROLE_NAME"
```

{{< /quickstart-extra >}}

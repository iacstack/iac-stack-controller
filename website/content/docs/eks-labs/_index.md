---
title: Legacy EKS lab with PVC
linkTitle: EKS labs
description: Review a Terraform plan in your terminal and approve creation of a security group on EKS Auto Mode.
weight: 12
toc_hide: true
hide_summary: true
---

This is a legacy lab, kept for existing exercise links and reference. The only recommended EKS Quickstart uses S3. Follow the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}).

Create one security group in an existing EKS Auto Mode sandbox, review the Terraform plan in your terminal, approve it, verify it in EC2 and remove it. Use one Bash session and a new private directory. Run one block at a time. Stop on any error.

> **v0.9.1** Use matching release assets. Confirm EKS qualification before running this lab. The EC2 policy still needs live testing. This lab incurs AWS charges. Use a dedicated cluster and disposable account, with no other workloads or data. Keep identifiers and logs private.

## 1. Check your access {#setup}

Use Linux or WSL x86-64 with Bash, kubectl, AWS CLI v2, Helm 3+, curl, sed, unzip and sha256sum. Select your sandbox kubeconfig and AWS credentials first. You need Linux amd64 worker capacity, EKS Pod Identity, encrypted EBS storage and outbound access to GitHub, GHCR, the Terraform Registry and AWS. The operator installs cluster resources, creates and passes a temporary IAM role and manages Pod Identity associations.

```bash
set -eo pipefail
umask 077
kubectl config current-context
kubectl get nodes
helm version --short
aws --version
export AWS_PAGER=""
aws sts get-caller-identity
```

Check the context, nodes, account and caller ARN against the sandbox. The empty pager setting keeps AWS CLI output in this terminal.

## 2. Install the prebuilt plugin {#plugin}

The plugin adds `kubectl iacstack` to your workstation and uses your current Kubernetes access. No Go build, clone or Argo CLI is required. From [GitHub Releases](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1) save `kubectl-iacstack-v0.9.1-linux-amd64.zip` and `kubectl-iacstack-SHA256SUMS` in this directory. Stop if either is missing.

```bash
set -eo pipefail
umask 077
VERSION=v0.9.1
ASSET="kubectl-iacstack-$VERSION-linux-amd64.zip"
sha256sum "$ASSET"
grep -Fx "$(sha256sum "$ASSET")" kubectl-iacstack-SHA256SUMS
```

Both checksums must match the release. Extract into a new directory and put it first on PATH for this terminal.

```bash
BIN="$HOME/.local/opt/kubectl-iacstack/$VERSION"
test ! -e "$BIN"
mkdir -p "$BIN"
unzip -q "$ASSET" -d "$BIN"
chmod +x "$BIN/kubectl-iacstack"
export PATH="$BIN:$PATH"
kubectl plugin list
kubectl iacstack version
test "$(kubectl iacstack version)" = "kubectl-iacstack $VERSION"
```

Expect one `kubectl-iacstack` and version `v0.9.1`. Resolve duplicate plugins before continuing.

## 3. Match the cluster, account and VPC {#identity}

Enter the sandbox region and cluster name. These commands read the cluster metadata. Expect `ACTIVE` and your chosen region.

```bash
read -rp 'AWS region: ' AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
export AWS_REGION EKS_CLUSTER
[[ "$AWS_REGION" =~ ^[a-z0-9-]+$ && "$EKS_CLUSTER" =~ ^[[:alnum:]][[:alnum:]_-]{0,99}$ ]]
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Match the EKS ARN and API endpoint to the active kubeconfig. This lab assumes a VPC owned by the same account. Stop if any comparison fails.

```bash
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.status --output text)" = ACTIVE
[[ "$LAB_VPC_ID" =~ ^vpc-[0-9a-f]+$ ]]
test "$(aws ec2 describe-vpcs --vpc-ids "$LAB_VPC_ID" --query 'Vpcs[0].OwnerId' --output text)" = "$AWS_ACCOUNT_ID"
printf '%s %s %s\n' "$AWS_ACCOUNT_ID" "$AWS_REGION" "$LAB_VPC_ID"
```

The controller and stack use `platform-system`. Argo and runner pods use `argo-workflows`. Require both namespaces to be unused and zero matching groups. Never adopt an existing lab.

```bash
STACK=manual-approval-security-group
STACK_TEMPLATE=iacstack-manual-aws-sg
SA=iacstack-aws-sg
IN_USE=$(kubectl get namespace platform-system argo-workflows --ignore-not-found -o name)
test -z "$IN_USE"
MATCHES=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)
test "$MATCHES" = 0
```

## 4. Check persistent storage {#storage}

The state needs a dedicated 1 Gi PVC. Each workflow also uses a temporary 1 Gi workspace for its private plan. Verify one encrypted default EBS StorageClass with `ebs.csi.eks.amazonaws.com` and `WaitForFirstConsumer`. Check its reclaim policy. If missing, have the platform owner [configure EBS for Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/create-storage-class.html) before proceeding.

```bash
kubectl get storageclass
kubectl get storageclass -o custom-columns=NAME:.metadata.name,ENCRYPTED:.parameters.encrypted,RECLAIM:.reclaimPolicy
```

## 5. Install Argo Workflows {#argo}

Argo runs the Terraform steps. Review uses Kubernetes, so the Argo web server stays disabled. Expect Helm to report `deployed`.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace argo-workflows --create-namespace \
  --set server.enabled=false --wait --timeout 5m
```

## 6. Create the runner identity {#runner}

The ServiceAccount can report step results. Only trusted operators may launch pods with this account or mount the state volume. Inspect each downloaded file before applying it. Use `REF=a72facdeab71adc8aebec89c1448101f6efdea6c` and stop if a file is missing or differs from the reviewed copy. The runner checks out the infrastructure at an immutable commit.

[quickstart-runner.yaml](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-runner.yaml)

{{< lab-file "eks-lab/quickstart-runner.yaml" >}}

```bash
REF=a72facdeab71adc8aebec89c1448101f6efdea6c
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
curl -fsSL "$LAB/quickstart-runner.yaml" -o runner.yaml
cat runner.yaml
```

Apply the reviewed copy. Expect `iacstack-aws-sg` in the Argo namespace.

```bash
kubectl apply -f runner.yaml
kubectl -n argo-workflows get serviceaccount "$SA"
```

## 7. Review trust and create the IAM role {#trust}

The trust policy restricts role assumption to the expected cluster, namespace and service account through [EKS session tags](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Confirm those values in the rendered JSON.

[quickstart-trust.json](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-trust.json)

{{< lab-file "eks-lab/quickstart-trust.json" >}}

```bash
curl -fsSL "$LAB/quickstart-trust.json" -o trust-template.json
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SA/" trust-template.json > trust.json
cat trust.json
```

Create a fresh role. Stop on a name collision. Never reuse or delete a pre-existing role. Save the returned ARN privately.

```bash
ROLE_NAME=iacstack-quickstart-role
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

## 8. Grant EC2 access {#policy}

Review the region, account, VPC, allowed actions and tag conditions. Keep `Project=iacstack-lab` and `Purpose=aws-sg-validation` intact through destruction. Stop on unexpected permissions or `AccessDenied`. Inspect the failing action and conditions before changing policy.

[quickstart-ec2.json](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-ec2.json)

{{< lab-file "eks-lab/quickstart-ec2.json" >}}

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

Attach only this inline policy to the role you just created. Compare the returned document with `ec2.json`.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
```

## 9. Associate EKS Pod Identity {#pod-identity}

EKS will provide temporary credentials to the runner. Save the association ID for cleanup.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace argo-workflows --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s\n' "$ROLE_ARN" "$ASSOC_ID"
```

Verify `argo-workflows`, `iacstack-aws-sg`, the new role ARN and `disableSessionTags=false`. Stop on a mismatch.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 10. Install IaC Stack Controller {#controller}

The chart installs the controller and CRDs. Its native profile resolves the exact Argo template name in the configured namespace with the authorized runner. Inspect these values first.

[quickstart-native.yaml](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-native.yaml)

{{< lab-file "eks-lab/quickstart-native.yaml" >}}

```bash
curl -fsSL "$LAB/quickstart-native.yaml" -o native.yaml
cat native.yaml
```

Install the matching chart. Expect `deployed` and a ready controller pod.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n platform-system --create-namespace -f native.yaml --wait --timeout 5m
kubectl -n platform-system get pods
```

## 11. Grant the technical claim {#claim}

The runner needs to read the named stack and create claim requests. These permissions do not let it approve a plan or edit stack status. Inspect both the Role and RoleBinding.

[quickstart-claim.yaml](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/eks-lab/quickstart-claim.yaml)

{{< lab-file "eks-lab/quickstart-claim.yaml" >}}

```bash
curl -fsSL "$LAB/quickstart-claim.yaml" -o claim.yaml
cat claim.yaml
```

Apply the role. Expect the binding to target the runner ServiceAccount.

```bash
kubectl apply -f claim.yaml
kubectl -n platform-system get rolebinding iacstack-sg-claim -o jsonpath='{.subjects}{"\n"}'
```

## 12. Register the WorkflowTemplate and state PVC {#workflow}

The template validates the source, saves the plan, publishes a text review and waits for managed approval. Before apply it checks the saved plan and obtains a technical claim. The state PVC survives each execution. Anyone with Workflow read access can see the review.

[quickstart-pvc.yaml](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/v0.9.1/eks-lab/quickstart-pvc.yaml)

{{< lab-file "v0.9.1/eks-lab/quickstart-pvc.yaml" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/eks-lab/quickstart-pvc.yaml -o quickstart-pvc.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-pvc.yaml > workflow.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat workflow.yaml
```

Check the runner version, commit, VPC, region and quoted account number. Apply only this reviewed copy. The PVC may stay `Pending` until the first pod starts.

```bash
kubectl apply -f workflow.yaml
kubectl -n argo-workflows get workflowtemplate "$STACK_TEMPLATE"
kubectl -n argo-workflows get pvc iacstack-manual-sg-state
```

## 13. Verify reviewer permissions {#reviewer}

Use the reviewer identity on this same cluster. Require `yes` for every command. Restore the operator identity before submitting the stack.

```bash
kubectl auth can-i get iacstacks.iacstack.io -n platform-system
kubectl auth can-i watch iacstacks.iacstack.io -n platform-system
kubectl auth can-i list iacstacks.iacstack.io -n platform-system
kubectl auth can-i create iacstackapprovals.iacstack.io -n platform-system
kubectl auth can-i get workflows.argoproj.io -n argo-workflows
kubectl auth can-i list pods -n argo-workflows
kubectl auth can-i get pods -n argo-workflows
kubectl auth can-i get pods --subresource=log -n argo-workflows
```

## 14. Declare the infrastructure {#stack}

Here is the complete IaCStack. `sourceRef` pins the Terraform root and commit. `workflowRef.name` selects the installed template. `inputs.vpc_id` receives your VPC. `Retain` keeps the group if someone deletes only the stack.

[quickstart-pvc-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/a72facdeab71adc8aebec89c1448101f6efdea6c/website/static/examples/v0.9.1/eks-lab/quickstart-pvc-stack.yaml)

{{< lab-file "v0.9.1/eks-lab/quickstart-pvc-stack.yaml" "open" >}}

```bash
curl -fsSL https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/v0.9.1/eks-lab/quickstart-pvc-stack.yaml -o stack-template.yaml
sed "s/LAB_VPC_ID/$LAB_VPC_ID/" stack-template.yaml > stack.yaml
kubectl create --dry-run=server -f stack.yaml
cat stack.yaml
```

Confirm the VPC, revision and template. Submit once. Wait for `Pending`. If the wait times out, inspect the status and logs before taking any other action.

```bash
kubectl create -f stack.yaml
STACK_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

Expect the stack to be waiting for approval. Inspect the steps and the plan log without exposing the output.

```bash
kubectl get iacstack -n platform-system
kubectl get iacstack "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step plan
```

## 15. Review the exact plan {#review}

The association shows intended configuration. Before approving, verify the plan pods' actual identity with the sandbox owner and rule out fallback to the node role. Also verify the principal of apply calls in authorized audit records. Multiple roles can share an AWS account. Stop if you cannot establish identity. This PVC runner needs no S3 access.

As the reviewer, capture the workflow UID and plan ID. The plugin checks the review digest through Kubernetes. Stop on a missing, altered or unreadable preview.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n platform-system
```

For creation expect `1 to add, 0 to change, 0 to destroy`, only `iacstack-lab-manual-sg` and the intended rules and tags. Compare redacted network identifiers with the setup records. To decline, [reject instead]({{< relref "/docs/eks-labs/manual-reject" >}}).

## 16. Approve by plan ID {#decision}

Approve only if the plan is correct. Confirm both IDs again before creating the `IaCStackApproval` within one hour. A changed ID requires a new review. Never approve an already rejected plan.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## 17. Verify in Kubernetes and EC2 {#verified}

Return to the operator. Require a successful execution with `Verified` and confirmed closure. If the apply failed or the outcome is uncertain, keep the PVC and inspect the current execution.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl get iacstack "$STACK" -n platform-system
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.reason}:{.status.execution.closure}')" = Verified:Confirmed
```

Find the group by VPC and name. Save the single group ID and verify the tags and rules. If anything differs, stop.

```bash
SG_ID=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].GroupId' --output text)
[[ "$SG_ID" =~ ^sg-[0-9a-f]+$ ]]
aws ec2 describe-security-groups --group-ids "$SG_ID" \
  --query 'SecurityGroups[].[GroupId,GroupName,VpcId,Tags,IpPermissions,IpPermissionsEgress]'
```

## 18. Request a destroy plan {#cleanup}

Keep the state and IAM association until AWS confirms deletion. Return to the original terminal and operator. Check the account, endpoint, stack UID and group ID against your records. Stop on any mismatch, active run or uncertain result.

```bash
set -eo pipefail
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl get iacstack "$STACK" -n platform-system
kubectl -n argo-workflows get pvc
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.closure}')" = Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].GroupId' --output text)" = "$SG_ID"
```

Request a new plan to remove only this group. Wait for another `Pending` decision.

```bash
unset WORKFLOW_UID PLAN_ID
kubectl patch iacstack "$STACK" -n platform-system --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
```

As reviewer, capture the new IDs. Expect `0 to add, 0 to change, 1 to destroy` and only the original lab group.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n platform-system
```

Approve the removal only if all details match. If rejected, the group remains. Stop and retain state.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n platform-system --plan-id "$PLAN_ID"
```

## 19. Verify destruction and remove state {#verify-destroy}

Return to the original operator. Require `Destroyed:Verified:Confirmed` and zero groups. Record the PV and its reclaim policy. If any check fails, leave the storage intact.

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
RESULT=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.result}:{.status.execution.reason}:{.status.execution.closure}')
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)" = 0
PV=$(kubectl -n argo-workflows get pvc iacstack-manual-sg-state -o jsonpath='{.spec.volumeName}')
test -n "$PV"
kubectl get pv "$PV"
```

Save any evidence you need first. These commands remove the stack, its completed workflows and its state PVC permanently. A retained PV may leave a billable EBS volume.

```bash
test "$RESULT" = Destroyed:Verified:Confirmed
test "$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.metadata.uid}')" = "$STACK_UID"
test -n "$STACK_UID"
kubectl delete -f stack.yaml
kubectl -n argo-workflows delete workflows.argoproj.io -l "iacstack.io/stack-uid=$STACK_UID" --cascade=foreground
kubectl -n argo-workflows delete pvc iacstack-manual-sg-state --timeout=2m
kubectl get pv "$PV" --ignore-not-found
```

## 20. Revoke the lab permissions {#revoke}

Check the role and association against the recorded ARN. Remove only the selected template, reviewed claim manifest, association and runner.

```bash
test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
test "$(aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query association.roleArn --output text)" = "$ROLE_ARN"
kubectl -n argo-workflows delete workflowtemplate "$STACK_TEMPLATE"
kubectl delete -f claim.yaml
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
kubectl delete -f runner.yaml
```

Remove the inline policy. Confirm the list is empty before deleting the temporary role. Check the association ID disappears.

```bash
aws iam delete-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2
aws iam list-role-policies --role-name "$ROLE_NAME" --query PolicyNames
```

```bash
aws iam delete-role --role-name "$ROLE_NAME"
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" --query 'associations[].associationId'
```

## 21. Remove the lab releases {#uninstall}

```bash
helm uninstall iacstack-controller -n platform-system
helm uninstall argo-workflows -n argo-workflows
kubectl -n argo-workflows get pvc
```

The original cluster, namespaces and CRDs remain. Check EBS for any retained volumes, including workspaces from failed runs. Do not delete namespaces to bypass storage checks. If setup stopped early, remove only recorded resources.

## Other paths {#how-to-read-the-lab-files}

[Troubleshooting]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}) · [Direct]({{< relref "/docs/eks-labs/direct-apply" >}}) · [OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Private S3 backend and artifacts]({{< relref "/docs/eks-labs/s3" >}})

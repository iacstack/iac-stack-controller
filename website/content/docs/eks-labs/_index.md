---
title: EKS quickstart with manual approval
linkTitle: EKS quickstart
description: Review a Terraform plan in your terminal and approve creation of a security group on EKS Auto Mode.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

[All hands-on labs]({{< relref "/docs/labs" >}})

Create a security group in your EKS Auto Mode VPC. You see the plan first. Terraform applies the change only after you approve that plan and the controller authorizes the execution.

**Lab preview.** The earlier test reached `Waiting` with native Argo approval. This new example uses `IaCStackApproval` from the first deployment. Its IAM policy and full lifecycle still need validation on a clean EKS cluster.

> **Disposable AWS account only.** This quickstart simplifies setup by giving the runner broad EC2 and S3 permissions. Anyone who can run a pod under its service account may use those permissions. Use a dedicated cluster with trusted operators, no other workloads or data and no shared access to other accounts. AWS charges apply. For production, scope each role to its required actions and resources. [Least privilege](#least-privilege)

## Before you start

- Use a disposable cluster with EKS Pod Identity, Linux amd64 nodes and access to GitHub, GHCR, Terraform Registry and AWS APIs. Reserve `platform-system` and `argo-workflows` for this lab. If you already have a controller or alias catalog, use another cluster.
- Use Bash in an empty directory with an authenticated AWS CLI v2, kubectl, Helm, curl, jq, sed and sha256sum. You need permission to install CRDs, configure RBAC, create a bucket and roles, attach and detach policies, pass the role to EKS and query EC2.
- Arrange trusted HTTPS access to Argo Server and a short-lived token with your platform team for step 7. Helm alone does not provide that access.

### Install the v0.6.0 plugin {#cli}

If `kubectl iacstack --help` already works with CLI v0.6.0, go to step 0. On x86-64 Linux or WSL with Docker, you can extract the binary from the runner image without installing Go. This alternative still needs a clean-machine test.

```bash
BIN="$HOME/.local/opt/iacstack-v0.6.0"
IMG=ghcr.io/iacstack/iacstack-runner-terraform@sha256:0d536215e831dd7d7ba7b684add5006758009ac250bfd130a8b9785b41d47e6b
mkdir -p "$BIN" &&
CID=$(docker create --platform linux/amd64 "$IMG") &&
docker cp "$CID:/usr/local/bin/iacstack" "$BIN/iacstack" &&
docker rm "$CID" &&
printf '%s\n' '#!/usr/bin/env bash' 'exec iacstack kubectl "$@"' > "$BIN/kubectl-iacstack" &&
chmod +x "$BIN/iacstack" "$BIN/kubectl-iacstack" &&
export PATH="$BIN:$PATH" &&
kubectl plugin list &&
kubectl iacstack --help
```

The `PATH` change lasts for this terminal. For `exec: iacstack: not found`, check `command -v iacstack` and `command -v kubectl-iacstack`. The plugin calls the binary.

## 0. Check the account, cluster and VPC

Start a separate shell with `bash`. Paste one block at a time in that session. If you use a named profile, select it now, using `export AWS_PROFILE` with your sandbox profile name. Stop on any error and fix it first. The check requires a commercial AWS cluster ARN in kubeconfig.

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
STACK=manual-approval-security-group
NS=platform-system
SA=iacstack-aws-sg
ARGO_NS=argo-workflows
kubectl config current-context
kubectl cluster-info
ARN=$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')
[[ "$ARN" =~ ^arn:aws:eks:([a-z0-9-]+):([0-9]{12}):cluster/([a-zA-Z0-9_-]+)$ ]] || { echo "Expected EKS ARN" >&2; exit 1; }
AWS_REGION=${BASH_REMATCH[1]}
K8S_ACCOUNT_ID=${BASH_REMATCH[2]}
EKS_CLUSTER=${BASH_REMATCH[3]}
export AWS_REGION
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --region "$AWS_REGION" --query Account --output text)
[[ "$AWS_ACCOUNT_ID" == "$K8S_ACCOUNT_ID" ]] || { echo "Check AWS_PROFILE" >&2; exit 1; }
ENDPOINT=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --region "$AWS_REGION" --output json |
  jq -er --arg url "$ENDPOINT" --arg arn "$ARN" '.cluster | select(.status == "ACTIVE" and .endpoint == $url and .arn == $arn)
    | .resourcesVpcConfig.vpcId | select(test("^vpc-[a-f0-9]+$"))')
printf 'Account %s | Cluster %s | Region %s | VPC %s\n' "$AWS_ACCOUNT_ID" "$EKS_CLUSTER" "$AWS_REGION" "$LAB_VPC_ID"
kubectl iacstack --help
```

Continue only if the account and VPC belong to the lab. Record the names and IDs printed throughout for cleanup.

## 1. Create a private bucket

Terraform writes state and its lock to `states/`. Argo writes artifacts to `artifacts/`. Both prefixes can contain sensitive data.

```bash
LAB_ID=$(date +%s)
IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --region "$AWS_REGION" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$IACSTACK_BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --output json | jq -e '.Status == "Enabled"'
```

## 2. Install Argo Workflows

Skip installation if compatible Argo is already installed in the lab namespace. Confirm it watches that namespace and accepts `client` authentication.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --create-namespace \
  --set server.secure=true --set 'server.authModes[0]=client' --wait --timeout 5m
```

Check the APIs before setting up the runner.

```bash
kubectl get crd workflows.argoproj.io workflowtemplates.argoproj.io workflowtaskresults.argoproj.io
```

## 3. Grant the runner Kubernetes and AWS access

### Identity and artifacts

The example's only ConfigMap tells Argo where to store artifacts. The template contains the scripts and the pod fetches code from Git.

```bash
kubectl -n "$ARGO_NS" create serviceaccount "$SA"
kubectl -n "$ARGO_NS" create role iacstack-sg-results \
  --verb=create,patch --resource=workflowtaskresults.argoproj.io
kubectl -n "$ARGO_NS" create rolebinding iacstack-sg-results \
  --role=iacstack-sg-results --serviceaccount="$ARGO_NS:$SA"
kubectl -n "$ARGO_NS" create configmap iacstack-lab-artifacts \
  --from-literal=s3="$(printf 's3:\n  bucket: %s\n  endpoint: s3.%s.amazonaws.com\n  region: %s\n  useSDKCreds: true\n' \
  "$IACSTACK_BUCKET" "$AWS_REGION" "$AWS_REGION")"
```

### Runner role for the disposable lab

Review the trust policy before creating the role. Keep EKS session tags enabled so only the selected cluster, namespace and service account match the conditions. [EKS session tags](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html)

```bash
BASE=https://raw.githubusercontent.com/iacstack/iac-stack-controller
LAB="$BASE/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/eks-lab"
curl -fsSL "$LAB/pod-trust.json" |
  jq -e --arg cluster "$EKS_CLUSTER" --arg arn "$ARN" --arg sa "$SA" '
    .Statement[0].Condition.StringEquals = {
      "aws:RequestTag/eks-cluster-arn": $arn,
      "aws:RequestTag/eks-cluster-name": $cluster,
      "aws:RequestTag/kubernetes-namespace": "argo-workflows",
      "aws:RequestTag/kubernetes-service-account": $sa
    }' > trust.json
cat trust.json
```

Create a new role for the runner. Record its ARN and check that it belongs to the account from step 0.

```bash
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

**Quickstart only.** The two AWS policies below can change or delete resources beyond this group and bucket. EC2 permissions also include Elastic Load Balancing, CloudWatch and Auto Scaling. Attach both only to the temporary runner role. Expect exactly these two policies. [AmazonEC2FullAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonEC2FullAccess.html) · [AmazonS3FullAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonS3FullAccess.html)

```bash
EC2_POLICY=arn:aws:iam::aws:policy/AmazonEC2FullAccess
S3_POLICY=arn:aws:iam::aws:policy/AmazonS3FullAccess
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$EC2_POLICY"
aws iam attach-role-policy --role-name "$ROLE_NAME" --policy-arn "$S3_POLICY"
aws iam list-attached-role-policies --role-name "$ROLE_NAME" --output json |
  jq -e --arg ec2 "$EC2_POLICY" --arg s3 "$S3_POLICY" '
    [.AttachedPolicies[].PolicyArn] | sort | select(. == ([$ec2, $s3] | sort))'
```

### EKS Pod Identity

Associate the runner role with the service account created above. Record the association ID.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s %s\n' "$ROLE_ARN" "$ASSOC_ID" "$IACSTACK_BUCKET"
```

Confirm the exact cluster, namespace, service account and role before continuing. Allow time for propagation. If the association already exists, inspect it before making changes.

```bash
aws eks describe-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" --output json |
  jq -e --arg cluster "$EKS_CLUSTER" --arg ns "$ARGO_NS" --arg sa "$SA" --arg role "$ROLE_ARN" '
    .association | select(.clusterName == $cluster and .namespace == $ns
      and .serviceAccount == $sa and .roleArn == $role and .disableSessionTags != true)
    | {clusterName, namespace, serviceAccount, roleArn}'
```

### Argo Server plan access

The server needs access to `artifacts/aws-sg/*/review.txt` in the new bucket. For a platform-managed installation, arrange this grant with the team and skip the block below. For a fresh, dedicated install from step 2, associate a second role with the server. It can only read the text review.

```bash
SERVER_SA=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server \
  -o jsonpath='{.spec.template.spec.serviceAccountName}')
[[ -n "$SERVER_SA" && "$SERVER_SA" != default && "$SERVER_SA" != "$SA" ]] || exit 1
READER_ROLE="iacstack-lab-review-$LAB_ID"
jq --arg sa "$SERVER_SA" \
  '.Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-service-account"] = $sa' \
  trust.json > reader-trust.json
jq -n --arg bucket "arn:aws:s3:::$IACSTACK_BUCKET" \
  '{Version:"2012-10-17",Statement:[
    {Effect:"Allow",Action:"s3:GetObject",Resource:($bucket+"/artifacts/aws-sg/*/review.txt")},
    {Effect:"Allow",Action:"s3:ListBucket",Resource:$bucket,
     Condition:{StringLike:{"s3:prefix":"artifacts/aws-sg/*/review.txt*"}}}
  ]}' > reader.json
READER_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --assume-role-policy-document file://reader-trust.json --query Role.Arn --output text)
aws iam put-role-policy --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --policy-name lab-review --policy-document file://reader.json
READER_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SERVER_SA" \
  --role-arn "$READER_ARN" --query association.associationId --output text)
printf '%s %s\n' "$READER_ARN" "$READER_ID"
aws eks describe-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID" --output json |
  jq -e --arg ns "$ARGO_NS" --arg sa "$SERVER_SA" --arg role "$READER_ARN" '
    .association | select(.namespace == $ns and .serviceAccount == $sa and .roleArn == $role)
    | {namespace, serviceAccount, roleArn}'
kubectl -n "$ARGO_NS" rollout restart deployment/argo-workflows-server
kubectl -n "$ARGO_NS" rollout status deployment/argo-workflows-server --timeout=5m
```

## 4. Install the controller with the manual alias

`manual-aws-sg` connects the stack to the template in step 5. This install creates a one-alias catalog. In shared environments keep the full `workflows` list in Git because Helm replaces that list on upgrade.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.6.0 --namespace "$NS" --create-namespace --wait --timeout 5m -f - <<'YAML'
controller:
  stackNamespace: platform-system
  watchAllNamespaces: false
defaultWorkflow: manual-aws-sg
workflows:
- name: manual-aws-sg
  namespace: argo-workflows
  templateRef:
    name: iacstack-manual-aws-sg
  serviceAccountName: iacstack-aws-sg
  contract:
    authorization: true
    controllerClaim: true
    reviewDigest: true
  parameters:
    input:
      intent: intent
    output:
      executionBinding: execution-binding
      executionProgress: execution-progress
      approvalRequest: approval-request
      authorizationRequest: authorization-request
      executionResult: execution-result
YAML
```

The runner reads the stack and requests authorization from the controller through `IaCStackClaim`. The operator holds decision permissions.

```bash
kubectl -n "$NS" create -f - <<'YAML'
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: iacstack-sg-claim
rules:
- apiGroups: ["iacstack.io"]
  resources: ["iacstacks"]
  resourceNames: ["manual-approval-security-group"]
  verbs: ["get"]
- apiGroups: ["iacstack.io"]
  resources: ["iacstackclaims"]
  verbs: ["create"]
YAML
kubectl -n "$NS" create rolebinding iacstack-sg-claim \
  --role=iacstack-sg-claim --serviceaccount="$ARGO_NS:$SA"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

## 5. Create one WorkflowTemplate

[Inspect the YAML](https://github.com/iacstack/iac-stack-controller/blob/f55eb6481bfab384a2512693290f2854ee2a652a/website/static/examples/eks-lab/quickstart-manual.yaml). This preview pins the download to a commit because the v0.6.0 tag does not include the file. The pod verifies the revisions of the module and [Terraform configuration](https://github.com/iacstack/iac-stack-controller/blob/ec20cee51f28b1d1ff482939f8c433f3ed59cad6/website/static/examples/eks-lab/terraform/security-group/main.tf). The plan is plain text.

```bash
REF=f55eb6481bfab384a2512693290f2854ee2a652a
curl -fsSL "$BASE/$REF/website/static/examples/eks-lab/quickstart-manual.yaml" -o quickstart-manual.yaml
echo 'a60a71d746143dc15cea09bef36bb8bf5a8fdb794f40dc3149bf9085dbd4cea2  quickstart-manual.yaml' | sha256sum -c -
sed "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g; s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g; s/LAB_REGION/$AWS_REGION/g; s/LAB_VPC_ID/$LAB_VPC_ID/g" \
  quickstart-manual.yaml > workflow.yaml
kubectl create --dry-run=server -f workflow.yaml
kubectl create -f workflow.yaml
```

## 6. Create the stack and follow the plan

Check that the name is available in the VPC. Expect `[]`. Stop if a group already exists.

```bash
lab_security_group() {
  aws ec2 describe-security-groups --region "$AWS_REGION" \
    --filters "Name=vpc-id,Values=$LAB_VPC_ID" "Name=group-name,Values=iacstack-lab-manual-sg" \
    --query 'SecurityGroups[].{ID:GroupId,VPC:VpcId,Name:GroupName,Tags:Tags}' --output json
}
lab_security_group | jq -e 'select(length == 0)'
```

This request starts the execution. `Retain` preserves the resource if someone deletes the stack.

```bash
kubectl create -f - <<YAML
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: manual-approval-security-group
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/terraform-aws-modules/terraform-aws-security-group.git
    path: examples/complete
    version: v4.13.0
  workflowRef:
    name: manual-aws-sg
  inputs:
    vpc_id: "$LAB_VPC_ID"
  lifecycle:
    deletionPolicy: Retain
YAML
set +e
kubectl iacstack list -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
```

Repeat `status` until the Workflow appears. Steps and logs become available as Argo creates the corresponding nodes and pods.

```bash
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack artifacts "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Validate
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Plan
```

On the first run, look for `1 to add, 0 to change, 0 to destroy` and wait for `Waiting`. The group should still be absent. On a later run with `NoChanges` the workflow ends without asking for approval.

## 7. Read the plan you will approve

Enter the trusted Argo Server HTTPS URL and your identity token without the `Bearer` prefix. For a private CA, export `CURL_CA_BUNDLE` with the CA certificate path. The CLI calls the Argo API and checks the artifact content.

```bash
read -rp 'Argo Server (https://...): ' IACSTACK_ARGO_URL
read -rsp 'Argo token: ' IACSTACK_ARGO_TOKEN
printf '\n'
export IACSTACK_ARGO_URL IACSTACK_ARGO_TOKEN
```

This block saves the ID only if the execution and plan stay the same after retrieval. If `PLAN_ID` does not appear, stop and check `status`.

```bash
pending_review() {
  kubectl get iacstack "$STACK" -n "$NS" -o json |
    jq -er '.status | select(.capabilities.managedApproval == true)
      | .execution.approval | select(.pending == true)
      | [.workflowUID, .planID, .preview.sha256]
      | select(all(.[]; type == "string" and length > 0)) | @tsv'
}
unset PLAN_ID
REVIEW=$(pending_review) &&
  kubectl iacstack plan "$STACK" -n "$NS" &&
  test "$REVIEW" = "$(pending_review)" &&
  PLAN_ID=$(cut -f2 <<< "$REVIEW") &&
  printf 'PLAN_ID=%s\n' "$PLAN_ID"
```

Check the account, VPC, name `iacstack-lab-manual-sg`, tags and every proposed action. Use logs for diagnostics. Base your decision on the verified plan.

## 8. Approve or reject

Choose **one** command within one hour. If the ID or execution changed, repeat step 7.

**Approve** allows the workflow to attempt the reviewed change.

```bash
test -n "${REVIEW:-}" && test "$REVIEW" = "$(pending_review)" &&
  kubectl iacstack approve "$STACK" -n "$NS" --plan-id "${PLAN_ID:?Review step 7}"
```

**Reject** ends the attempt without applying the change. Check status and confirm the group is still absent if you rejected creation.

```bash
test -n "${REVIEW:-}" && test "$REVIEW" = "$(pending_review)" &&
  kubectl iacstack reject "$STACK" -n "$NS" --plan-id "${PLAN_ID:?Review step 7}"
```

After rejection, expect `ApprovalRejected` and an empty list for a rejected create. Skip the apply logs and proceed to step 10 once the execution ends.

```bash
kubectl iacstack status "$STACK" -n "$NS"
lab_security_group
```

## 9. Verify the result in AWS

After approval, track the run until `Succeeded` with result `Verified`. Confirm exactly one group in the expected VPC and record its ID.

```bash
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Apply
lab_security_group
```

## 10. Remove what the lab created {#cleanup}

**If you created the group**, confirm the ID, account and VPC. Request explicit destruction. Deleting the stack with `Retain` would leave the group in AWS. If you rejected creation and the group is absent, skip the destroy request.

```bash
unset PLAN_ID REVIEW
kubectl patch iacstack "$STACK" -n "$NS" --type merge \
  -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Wait for the **new** run to reach `Waiting`. Repeat steps 7 and 8 with the new ID. Approve only if the plan removes just the lab group. Wait for completion and confirm `[]`. On failure or uncertain results, keep the stack, bucket and permissions for investigation.

```bash
kubectl iacstack status "$STACK" -n "$NS"
lab_security_group
```

Once the execution has ended and the group is absent, remove resources dedicated to this lab. If the controller already removed the stack, the first delete may find nothing.

```bash
(
  set -eo pipefail
  test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
  test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
  test "$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)" = "$ROLE_ARN"
  lab_security_group | jq -e 'select(length == 0)'
  kubectl delete iacstack "$STACK" -n "$NS" --ignore-not-found
  kubectl delete -f workflow.yaml
  kubectl -n "$NS" delete rolebinding,role iacstack-sg-claim
  kubectl -n "$ARGO_NS" delete rolebinding,role iacstack-sg-results
  kubectl -n "$ARGO_NS" delete configmap iacstack-lab-artifacts
  aws eks delete-pod-identity-association --region "$AWS_REGION" \
    --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
  kubectl -n "$ARGO_NS" delete serviceaccount "$SA"
  aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn "$EC2_POLICY"
  aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn "$S3_POLICY"
  aws iam list-attached-role-policies --role-name "$ROLE_NAME" --output json |
    jq -e '.AttachedPolicies | length == 0'
  aws iam delete-role --region "$AWS_REGION" --role-name "$ROLE_NAME"
)
unset IACSTACK_ARGO_TOKEN
```

The policy count must reach zero before role deletion. If setup stopped before the stack was created, remove only the associations and resources you recorded, including both attached policies.

If you created the reader role in step 3, remove it. For shared Argo, have the platform team revoke bucket access.

```bash
(
  set -eo pipefail
  test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
  test "$(aws iam get-role --role-name "${READER_ROLE:?}" --query Role.Arn --output text)" = "${READER_ARN:?}"
  aws eks delete-pod-identity-association --region "$AWS_REGION" \
    --cluster-name "$EKS_CLUSTER" --association-id "${READER_ID:?}"
  aws iam delete-role-policy --region "$AWS_REGION" --role-name "${READER_ROLE:?}" --policy-name lab-review
  aws iam delete-role --region "$AWS_REGION" --role-name "$READER_ROLE"
)
```

The versioned bucket continues to incur costs. After the retention period, remove versions, delete markers and the bucket according to account policy. Uninstall **only** releases that you installed for this lab.

```bash
helm uninstall iacstack-controller -n "$NS"
```

If you installed Argo in step 2 and no other workflows use it, remove it too.

```bash
helm uninstall argo-workflows -n "$ARGO_NS"
```

## Least privilege for production {#least-privilege}

For a separate evaluation, generate a narrower policy from the v0.6.0 template. This example uses the variables from steps 0–3 and writes a local file. It still requires validation on EKS. Keeping FullAccess attached would invalidate a least-privilege test.

```bash
curl -fsSL "$LAB/sg-permissions.json" |
  sed "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g; s/LAB_REGION/$AWS_REGION/g; s/LAB_VPC_ID/$LAB_VPC_ID/g; s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" |
  jq -e '.Statement |= map(
    if .Action == "s3:ListBucket" then
      .Condition.StringLike["s3:prefix"] = ["env:/*","states/manual-approval-security-group/*","artifacts/aws-sg/*"]
    elif .Action == "s3:DeleteObject" then
      .Resource |= map(select(endswith("/manual-approval-security-group/terraform.tfstate.tflock")))
    elif (.Resource | type) == "array" then
      .Resource |= map(select(contains("direct-apply") | not))
    else . end)' > runner.json
cat runner.json
```

Test with a separate restricted role. Verify the state key, lock contention and release, artifact write and review reads, EC2 tags and cleanup. Check denial outside the intended paths, VPC and tags. Review tag reuse across groups and scope any KMS access to the required key. [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)

## Troubleshooting

| Symptom | What to check |
|---|---|
| `ExecutionFailed` | Use `steps` and `logs --step` from step 6 on the failed execution. Check the first pod error. |
| `AccessDenied` | Identify the action, role and key. Check `terraform.tfstate`, `terraform.tfstate.tflock` with `use_lockfile=true`, artifacts and group tags separately. |
| `plan` returns 401, 403 or TLS errors | Check token expiry, RBAC, certificate and server access to `review.txt`. |
| `managedApproval: false` or `approval gate does not match the recorded Workflow` | Confirm the alias in step 4 and template in step 5. Stop if the execution uses the legacy gate. Do not patch the Argo node manually. |

## Other scenarios {#how-to-read-the-lab-files}

The [native approval]({{< relref "/docs/eks-labs/manual-approval" >}}), [direct apply]({{< relref "/docs/eks-labs/direct-apply" >}}) and [OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) guides have a different setup. To reproduce them in a separate environment, follow the [previous guide](https://github.com/iacstack/iac-stack-controller/blob/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31/website/content/docs/eks-labs/_index.md). In step 2 of that guide, replace the `lab-assets` directive by extracting `website/static/examples/eks-lab` from the [matching archive](https://github.com/iacstack/iac-stack-controller/archive/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31.zip).

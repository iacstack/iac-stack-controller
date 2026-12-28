---
title: Advanced S3 lab – Prepare the EKS sandbox
description: Set up the private backend, workflow identity and review permissions for the manual quickstart.
weight: 31
---

**v0.8.5.** Start after [plugin verification]({{< relref "/docs/getting-started/install-cli" >}}). Use a new directory on Linux or WSL with Bash, AWS CLI v2, kubectl, Helm 3+, curl, sed, jq, OpenSSL 1.1.1+ and sha256sum.

> Use a disposable account and a dedicated EKS Auto Mode cluster. AWS charges apply. Isolate the bucket and limit use of the runner service account. [Check EC2 and S3 permissions]({{< relref "/docs/eks-labs/s3-troubleshooting" >}}#least-privilege).

Require EKS Pod Identity with session tags, Linux amd64 nodes, outbound access to GitHub, GHCR, Terraform Registry and AWS, and empty lab namespaces. Arrange private trusted HTTPS access to Argo Server and a short-lived reviewer token with your platform team. Helm alone cannot provide these. The operator needs cluster installation, IAM role management, PassRole, S3 and EKS association permissions.

## 1. Confirm identity before creating anything {#eks-identity}

Select your sandbox credentials. Use a separate [EKS kubeconfig](https://docs.aws.amazon.com/cli/latest/reference/eks/update-kubeconfig.html) for this session. Run one block at a time. Stop on error. Keep all names and IDs private for [cleanup]({{< relref "/docs/eks-labs/s3-cleanup" >}}).

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
read -rp 'AWS region: ' AWS_REGION
export AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
aws sts get-caller-identity
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Require `ACTIVE`. Confirm account, region, VPC and endpoint against your lab records. The next checks require the cluster ARN in kubeconfig.

```bash
export KUBECONFIG="$PWD/argo-eks.yaml"
test ! -e "$KUBECONFIG"
aws eks update-kubeconfig --region "$AWS_REGION" --name "$EKS_CLUSTER" --kubeconfig "$KUBECONFIG"
kubectl config current-context
kubectl get nodes
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.8.5"
```

Check for existing resources. Expect no lab namespaces and zero matching groups.

```bash
VERSION=v0.8.5
NS=platform-system
STACK=manual-approval-security-group
ARGO_NS=argo-workflows
SA=iacstack-aws-sg
EXISTING=$(kubectl get namespace "$NS" "$ARGO_NS" --ignore-not-found -o name)
test -z "$EXISTING"
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)'
```

## 2. Create a private versioned bucket {#eks-bucket}

Terraform stores state and lock under `states/`. Argo stores private artifacts under `artifacts/`. Expect `Enabled`.

```bash
LAB_ID=$(date +%s)
IACSTACK_BUCKET="iacstack-lab-$AWS_ACCOUNT_ID-$LAB_ID"
aws s3 mb "s3://$IACSTACK_BUCKET" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --public-access-block-configuration 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true'
aws s3api put-bucket-versioning --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --versioning-configuration Status=Enabled
aws s3api get-bucket-versioning --region "$AWS_REGION" --bucket "$IACSTACK_BUCKET" \
  --expected-bucket-owner "$AWS_ACCOUNT_ID" --query Status --output text
```

Verify ownership, public access blocks and default encryption. Expect all four controls enabled and `AES256` (SSE-S3). Stop if the bucket requires KMS.

```bash
aws s3api get-public-access-block --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID"
aws s3api get-bucket-encryption --bucket "$IACSTACK_BUCKET" --expected-bucket-owner "$AWS_ACCOUNT_ID" \
  --query 'ServerSideEncryptionConfiguration.Rules[].ApplyServerSideEncryptionByDefault.SSEAlgorithm'
```

## 3. Install Argo and the runner account {#eks-argo}

Keep the server internal with client authentication. For this disposable lab, create a one-day certificate for the loopback tunnel. Keep the key private. Share only the certificate with the reviewer through a trusted channel.

```bash
kubectl create namespace "$ARGO_NS"
openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj '/CN=localhost' \
  -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1,DNS:argo-workflows-server.argo-workflows.svc,DNS:argo-workflows-server.argo-workflows.svc.cluster.local' \
  -keyout argo.key -out argo.crt
kubectl -n "$ARGO_NS" create secret tls quickstart-argo-tls --cert=argo.crt --key=argo.key
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --set server.secure=true --set 'server.authModes[0]=client' \
  --set-string 'server.extraArgs[0]=--tls-certificate-secret-name=quickstart-argo-tls' \
  --wait --timeout 5m
```

[Review the manifests](https://github.com/iacstack/iac-stack-controller/tree/v0.8.5/website/static/examples/eks-lab). The runner account can create and patch step results.

{{< lab-file "eks-lab/quickstart-runner.yaml" >}}

```bash
REF=v0.8.5
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
kubectl apply -f "$LAB/quickstart-runner.yaml"
kubectl -n "$ARGO_NS" get serviceaccount "$SA"
```

## 4. Create the temporary runner role {#eks-runner-role}

Review the [session tag conditions](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Only the chosen cluster, namespace and runner account should match.

{{< lab-file "eks-lab/quickstart-trust.json" >}}

```bash
curl -fsSL "$LAB/quickstart-trust.json" -o trust-template.json
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SA/" trust-template.json > trust.json
cat trust.json
```

Create the role. Check its ARN.

```bash
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

Inspect the two inline policies before granting access. The [EC2 policy](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-ec2.json) limits changes to the lab VPC and groups tagged `Project=iacstack-lab` and `Purpose=aws-sg-validation`. Keep both tags unchanged. Confirm the account, region and VPC.

{{< lab-file "eks-lab/quickstart-ec2.json" >}}

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

The [S3 policy](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/quickstart-s3.json) grants access to the default workspace state, lock and four artifact paths in this dedicated bucket. Only the lock is deletable by the runner. Check the bucket and object names.

{{< lab-file "eks-lab/quickstart-s3.json" >}}

```bash
curl -fsSL "$LAB/quickstart-s3.json" -o s3-template.json
sed "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" s3-template.json > s3.json
cat s3.json
```

Grant only these two policies to the new role. Compare the returned documents with the local files. Expect no attached managed policies.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3 --policy-document file://s3.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-s3 --query PolicyDocument
aws iam list-attached-role-policies --role-name "$ROLE_NAME" --query 'AttachedPolicies[].PolicyArn'
```

Associate the role with the runner and record the association ID.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s %s\n' "$ROLE_ARN" "$ASSOC_ID" "$IACSTACK_BUCKET"
```

Confirm the service account, role and enabled session tags.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 5. Let Argo Server read the review {#eks-reader-role}

Use a separate role that reads only `artifacts/aws-sg/*/review.txt`. Keep the saved plan and state private. Inspect both policies before proceeding.

{{< lab-file "eks-lab/quickstart-reader.json" >}}

```bash
SERVER_SA=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server -o jsonpath='{.spec.template.spec.serviceAccountName}')
[[ -n "$SERVER_SA" && "$SERVER_SA" != default && "$SERVER_SA" != "$SA" ]] || exit 1
READER_ROLE="iacstack-lab-review-$LAB_ID"
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SERVER_SA/" trust-template.json > reader-trust.json
curl -fsSL "$LAB/quickstart-reader.json" | sed "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" > reader.json
cat reader-trust.json reader.json
```

Create the reader role and grant it the review policy.

```bash
READER_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --assume-role-policy-document file://reader-trust.json --query Role.Arn --output text)
test "$READER_ARN" = "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$READER_ROLE"
aws iam put-role-policy --region "$AWS_REGION" --role-name "$READER_ROLE" \
  --policy-name lab-review --policy-document file://reader.json
```

Associate the reader role and confirm the server identity.

```bash
READER_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SERVER_SA" \
  --role-arn "$READER_ARN" --query association.associationId --output text)
printf '%s %s\n' "$READER_ARN" "$READER_ID"
```

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$READER_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

Restart only this dedicated server to activate Pod Identity.

```bash
kubectl -n "$ARGO_NS" rollout restart deployment/argo-workflows-server
kubectl -n "$ARGO_NS" rollout status deployment/argo-workflows-server --timeout=5m
```

A successful rollout only proves readiness. Check every active server pod for the reader account, both Pod Identity variables and the projected token mount. Print no credentials. If this fails, wait for the association to propagate, repeat the restart and check again before continuing.

```bash
SERVER_SELECTOR=$(kubectl -n "$ARGO_NS" get deployment argo-workflows-server -o json |
  jq -er '.spec.selector.matchLabels | to_entries | map(.key+"="+.value) | join(",") | select(length>0)')
kubectl -n "$ARGO_NS" get pods -l "$SERVER_SELECTOR" -o json |
  jq -e --arg sa "$SERVER_SA" '
    [.items[] | select(.metadata.deletionTimestamp == null)] |
    length > 0 and all(.[];
      .spec.serviceAccountName == $sa and
      any(.spec.containers[];
        ([.env[]?.name] | contains(["AWS_CONTAINER_CREDENTIALS_FULL_URI","AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"])) and
        any(.volumeMounts[]?; .mountPath == "/var/run/secrets/pods.eks.amazonaws.com/serviceaccount")
      ))'
```

## 6. Prepare two local manifests {#eks-manifests}

Verify the template checksum before filling in your lab details. The runner checks out the pinned [Terraform configuration](https://github.com/iacstack/iac-stack-controller/blob/cf03c988831ea640e7a9899b109e499ba6b5aa9a/website/static/examples/eks-lab/terraform/security-group/main.tf).

```bash
curl -fsSL "$LAB/quickstart-manual.yaml" -o quickstart-manual.yaml
echo '4137d26bc74bd88c31ab473ecaea983896d7dc318fb51938fd49ca7e940746c6  quickstart-manual.yaml' | sha256sum -c -
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_STATE_BUCKET/$IACSTACK_BUCKET/g" \
  -e "s/LAB_REGION/$AWS_REGION/g" -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-manual.yaml > workflow.yaml
curl -fsSL "$LAB/quickstart-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat stack.yaml
```

Confirm the VPC and `manual-aws-sg` alias. Keep these files private.

## Reviewer permissions {#reviewer}

After controller installation, run these checks as the reviewer. Require `yes` for each. Restore the operator identity before submitting the stack.

```bash
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl auth can-i get iacstacks.iacstack.io -n "$NS"
kubectl auth can-i watch iacstacks.iacstack.io -n "$NS"
kubectl auth can-i list iacstacks.iacstack.io -n "$NS"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i list pods -n "$ARGO_NS"
kubectl auth can-i get pods -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

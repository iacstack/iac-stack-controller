---
title: Prepare the EKS sandbox
description: Set up the EBS storage, workflow identity and review permissions for the manual quickstart.
weight: 11
---

**v0.7.0 preview.** Start only after release and [plugin verification]({{< relref "/docs/getting-started/install-cli" >}}). Use a new directory on Linux or WSL with Bash, AWS CLI v2, kubectl, Helm 3+, curl and sed.

> Use a disposable AWS account and dedicated EKS Auto Mode cluster. The temporary runner has EC2 permissions for this lab. Only trusted operators may launch pods with its identity. Keep other workloads, data and cross-account access out of this lab. AWS charges apply. Use [least privilege]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#least-privilege) in production.

Require EKS Pod Identity with session tags, Linux amd64 nodes, outbound access to GitHub, GHCR, Terraform Registry and AWS, and empty lab namespaces. The operator must install cluster resources, create and pass IAM roles and manage Pod Identity associations.

## 1. Confirm identity before creating anything

Select your sandbox credentials and kubeconfig first. Run one block at a time. Stop on error. Keep all names and IDs private for [cleanup]({{< relref "/docs/eks-labs/manual-cleanup" >}}).

```bash
set -eo pipefail
umask 077
export AWS_PAGER=""
read -rp 'AWS region: ' AWS_REGION
export AWS_REGION
read -rp 'EKS cluster: ' EKS_CLUSTER
kubectl config current-context
aws sts get-caller-identity
aws eks describe-cluster --name "$EKS_CLUSTER" --query 'cluster.[arn,status,endpoint,resourcesVpcConfig.vpcId]'
```

Require `ACTIVE`. Confirm account, region, VPC and endpoint against your lab records. The next checks require the cluster ARN in kubeconfig.

```bash
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ARN="arn:aws:eks:$AWS_REGION:$AWS_ACCOUNT_ID:cluster/$EKS_CLUSTER"
ENDPOINT=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.endpoint --output text)
LAB_VPC_ID=$(aws eks describe-cluster --name "$EKS_CLUSTER" --query cluster.resourcesVpcConfig.vpcId --output text)
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl iacstack version)" = "kubectl-iacstack v0.7.0"
```

Check for existing resources. Continue only if both checks pass with no lab namespaces and zero matching groups.

```bash
VERSION=v0.7.0
NS=platform-system
STACK=manual-approval-security-group
ARGO_NS=argo-workflows
SA=iacstack-aws-sg
IN_USE=$(kubectl get namespace "$NS" "$ARGO_NS" --ignore-not-found -o name)
test -z "$IN_USE"
MATCHES=$(aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'length(SecurityGroups)' --output text)
test "$MATCHES" = 0
```

## 2. Check the default StorageClass

Require one encrypted default EBS StorageClass for a 1 Gi state volume and a temporary 1 Gi workspace per execution. On Auto Mode, look for `ebs.csi.eks.amazonaws.com` and `WaitForFirstConsumer`. Stop if it is missing. Ask the platform owner to [configure EBS for Auto Mode](https://docs.aws.amazon.com/eks/latest/userguide/create-storage-class.html).

```bash
kubectl get storageclass
kubectl get storageclass -o custom-columns=NAME:.metadata.name,ENCRYPTED:.parameters.encrypted,RECLAIM:.reclaimPolicy
```

## 3. Install Argo and the runner account

Install Argo Workflows. The review uses the Kubernetes API.

```bash
helm install argo-workflows argo-workflows \
  --repo https://argoproj.github.io/argo-helm --version 2.0.20 \
  --namespace "$ARGO_NS" --create-namespace \
  --set server.enabled=false --wait --timeout 5m
```

[Review the manifests](https://github.com/iacstack/iac-stack-controller/tree/98461494b6809c8b2dae3b0c7cd90cfa6f29624c/website/static/examples/eks-lab). The runner account can create and patch step results.

```bash
REF=98461494b6809c8b2dae3b0c7cd90cfa6f29624c
LAB="https://raw.githubusercontent.com/iacstack/iac-stack-controller/$REF/website/static/examples/eks-lab"
kubectl apply -f "$LAB/quickstart-runner.yaml"
kubectl -n "$ARGO_NS" get serviceaccount "$SA"
```

## 4. Create the temporary runner role

Review the [session tag conditions](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-abac.html). Only the chosen cluster, namespace and runner account should match.

```bash
curl -fsSL "$LAB/quickstart-trust.json" -o trust-template.json
sed -e "s|LAB_CLUSTER_ARN|$ARN|" -e "s/LAB_CLUSTER_NAME/$EKS_CLUSTER/" \
  -e "s/LAB_SERVICE_ACCOUNT/$SA/" trust-template.json > trust.json
cat trust.json
```

Create the role. Check its ARN.

```bash
LAB_ID=$(date +%s)
ROLE_NAME="iacstack-lab-sg-$LAB_ID"
ROLE_ARN=$(aws iam create-role --region "$AWS_REGION" --role-name "$ROLE_NAME" \
  --assume-role-policy-document file://trust.json --query Role.Arn --output text)
printf '%s\n' "$ROLE_ARN"
[[ "$ROLE_ARN" == "arn:aws:iam::${AWS_ACCOUNT_ID}:role/$ROLE_NAME" ]] || exit 1
```

Inspect the [EC2 policy](https://github.com/iacstack/iac-stack-controller/blob/98461494b6809c8b2dae3b0c7cd90cfa6f29624c/website/static/examples/eks-lab/quickstart-ec2.json) before granting access. Check the account, region, VPC, actions and conditions. Group changes require the lab VPC and both tags `Project=iacstack-lab` and `Purpose=aws-sg-validation`. Keep both unchanged. EKS validation is pending.

```bash
curl -fsSL "$LAB/quickstart-ec2.json" -o ec2-template.json
sed -e "s/LAB_ACCOUNT_ID/$AWS_ACCOUNT_ID/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" ec2-template.json > ec2.json
cat ec2.json
```

Apply this inline policy to the new role only. Compare the returned document with `ec2.json`.

```bash
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --policy-document file://ec2.json
aws iam get-role-policy --role-name "$ROLE_NAME" --policy-name lab-ec2 --query PolicyDocument
```

Associate the role with the runner and record the association ID.

```bash
ASSOC_ID=$(aws eks create-pod-identity-association --region "$AWS_REGION" \
  --cluster-name "$EKS_CLUSTER" --namespace "$ARGO_NS" --service-account "$SA" \
  --role-arn "$ROLE_ARN" --query association.associationId --output text)
printf '%s %s\n' "$ROLE_ARN" "$ASSOC_ID"
```

Check the namespace, service account and role. Require `disableSessionTags` to be false.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID" \
  --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## 5. Prepare the workflow and the stack

Download the pinned template and the stack. Replace only the sandbox identifiers. The workflow uses a persistent PVC named `iacstack-manual-sg-state`. Reserve it exclusively for this stack.

```bash
curl -fsSL "$LAB/quickstart-pvc.yaml" -o quickstart-pvc.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" quickstart-pvc.yaml > workflow.yaml
curl -fsSL "$LAB/quickstart-pvc-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat stack.yaml
```

Confirm the VPC and `manual-aws-sg` alias. Return to [the quickstart]({{< relref "/docs/eks-labs" >}}) in this terminal. Keep these files private.

## Reviewer permissions {#reviewer}

After controller installation, run these checks as the reviewer. Require `yes` for each. Restore the operator identity before submitting the stack.

```bash
kubectl auth can-i get iacstacks.iacstack.io -n "$NS"
kubectl auth can-i watch iacstacks.iacstack.io -n "$NS"
kubectl auth can-i list iacstacks.iacstack.io -n "$NS"
kubectl auth can-i create iacstackapprovals.iacstack.io -n "$NS"
kubectl auth can-i get workflows.argoproj.io -n "$ARGO_NS"
kubectl auth can-i list pods -n "$ARGO_NS"
kubectl auth can-i get pods -n "$ARGO_NS"
kubectl auth can-i get pods --subresource=log -n "$ARGO_NS"
```

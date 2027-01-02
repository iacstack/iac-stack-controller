---
title: Direct apply on EKS
archiveVersion: v0.8.5
weight: 20
aliases: ["/docs/tutorials/direct-apply/"]
---

**Historical lab.** Keep the pinned versions together. For a new installation use the [Quickstart]({{< relref "/docs/getting-started" >}}).

**v0.8.5.** Start in a new, isolated lab. The workflows share a stack name and state volume. Never switch templates on an existing stack to try this exercise.

Direct applies any planned change **without human review**, including destruction. Use it only when the workflow and all authorized requests can be trusted to change the lab. For a human decision use the manual quickstart.

The template owns the checkout and checks the revision, state binding and saved plan digest before claiming authorization to apply. A normal empty plan returns `NoChanges`.

## 1. Prepare the lab

AWS charges apply. Complete steps 1–11 of the [legacy EKS PVC lab]({{< relref "/docs/eks-labs" >}}#setup) only. Keep the same terminal and credentials. The sandbox role, SG, VPC, state volume and Pod Identity are identical to the manual scenario. Check the account and endpoint again before installing anything.

[direct-pvc.yaml](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/direct-pvc.yaml)

{{< lab-file "eks-lab/direct-pvc.yaml" >}}

[direct-pvc-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/v0.8.5/website/static/examples/eks-lab/direct-pvc-stack.yaml)

{{< lab-file "eks-lab/direct-pvc-stack.yaml" "open" >}}

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
STACK_TEMPLATE=iacstack-eks-direct-pvc
curl -fsSL "$LAB/direct-pvc.yaml" -o template.yaml
sed -e "s/LAB_ACCOUNT_ID/\"$AWS_ACCOUNT_ID\"/g" -e "s/LAB_REGION/$AWS_REGION/g" \
  -e "s/LAB_VPC_ID/$LAB_VPC_ID/g" template.yaml > workflow.yaml
curl -fsSL "$LAB/direct-pvc-stack.yaml" | sed "s/LAB_VPC_ID/$LAB_VPC_ID/" > stack.yaml
kubectl apply --dry-run=server -f workflow.yaml
cat workflow.yaml stack.yaml
```

Confirm the VPC and template. Register only the selected workflow.

```bash
kubectl apply -f workflow.yaml
kubectl -n argo-workflows get workflowtemplate "$STACK_TEMPLATE"
```

## 2. Submit the stack

Expect `workflowRef.name` to select `iacstack-eks-direct-pvc` by its exact name. Stop on a missing template or a permission error.

```bash
kubectl create -f stack.yaml
STACK_UID=$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.metadata.uid}')
test -n "$STACK_UID"
```

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=condition=Ready --timeout=10m
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step plan
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

Expect `Verified` and one SG. Record its ID, tags and VPC privately.

## Clean up

Use the original operator session. Confirm the group ID, account, VPC and terminal status before requesting removal. Keep the PVC and permissions until AWS confirms deletion. `Retain` preserves the SG if you only delete the stack.

```bash
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
test "$(kubectl get iacstack "$STACK" -n platform-system -o jsonpath='{.status.execution.closure}')" = Confirmed
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

This command authorizes **immediate** destruction in this lab. There is no approval prompt.

```bash
kubectl patch iacstack "$STACK" -n platform-system --type merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

```bash
kubectl -n platform-system wait iacstack/"$STACK" --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m
```

Continue at [destruction verification]({{< relref "/docs/eks-labs" >}}#verify-destroy). Require `Destroyed:Verified:Confirmed` and zero matches before deleting the state, revoking temporary IAM access and removing lab releases. Check `STACK_TEMPLATE` against this exercise before deleting the template.

[Advanced composition]({{< relref "/docs/eks-labs/direct-composable" >}}) uses a separate lab and storage setup.

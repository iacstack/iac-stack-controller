---
title: EKS quickstart with manual approval
linkTitle: EKS quickstart
description: Review a Terraform plan in your terminal and approve creation of a security group on EKS Auto Mode.
weight: 12
aliases: ["/docs/getting-started/eks/"]
toc_hide: true
hide_summary: true
---

Create one security group with Terraform. Review the plan in your terminal before authorizing any change.

> **v0.7.0 preview.** Wait for qualification and publication of the plugin, chart and runner. Use a disposable AWS account. The temporary runner uses a scoped EC2 policy pending EKS validation. AWS charges apply.

[Install the plugin]({{< relref "/docs/getting-started/install-cli" >}}), then [prepare the sandbox]({{< relref "/docs/eks-labs/manual-setup" >}}). Keep that Bash session open. The lab uses Pod Identity and persistent EBS storage. Anyone with Workflow read access can see the review text.

## 1. Check the target

Expect the sandbox account and cluster. Stop on any mismatch or error.

```bash
set -e
kubectl config current-context
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].name}')" = "$ARN"
test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$ENDPOINT"
kubectl iacstack version
```

## 2. Register the manual workflow

Install the controller with the `manual-aws-sg` alias. Grant the runner claim access and register its template and 1 Gi state volume.

```bash
helm install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version "${VERSION#v}" -n "$NS" --create-namespace -f "$LAB/quickstart-values.yaml" --wait
kubectl apply -f "$LAB/quickstart-claim.yaml"
kubectl apply -f workflow.yaml
```

## 3. Request the group

[Check reviewer access]({{< relref "/docs/eks-labs/manual-setup" >}}#reviewer). As the operator, submit the stack and wait for `Pending`.

```bash
kubectl create -f stack.yaml
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.approvalState}'=Pending --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

## 4. Review the pending plan {#review}

Use the reviewer identity. The CLI verifies the inline review through Kubernetes. Save both IDs. Stop on read or digest failure.

```bash
WORKFLOW_UID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}')
PLAN_ID=$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.planID}')
kubectl iacstack plan "$STACK" -n "$NS"
```

For creation, expect only `iacstack-lab-manual-sg` in the chosen VPC and `1 to add, 0 to change, 0 to destroy`. Check all tags and rules. Verify redacted identifiers against the records from setup. To decline, [reject instead]({{< relref "/docs/eks-labs/manual-reject" >}}).

## 5. Approve {#decision}

Submit one `IaCStackApproval` within an hour. If the gate changed, repeat the review. The runner still needs technical authorization and a claim.

```bash
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
test "$WORKFLOW_UID:$PLAN_ID" = "$(kubectl get iacstack "$STACK" -n "$NS" -o jsonpath='{.status.execution.approval.workflowUID}:{.status.execution.approval.planID}')"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$PLAN_ID"
```

## 6. Verify in AWS {#verified}

Wait for `Verified`, then confirm one group in the expected VPC. Save its ID.

```bash
kubectl -n "$NS" wait iacstack/"$STACK" --for=jsonpath='{.status.execution.finishedAt}' --timeout=10m
kubectl iacstack status "$STACK" -n "$NS"
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$LAB_VPC_ID" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,VpcId,Tags]'
```

## Clean up {#cleanup}

[Destroy the group and remove lab permissions]({{< relref "/docs/eks-labs/manual-cleanup" >}}). `Retain` leaves the group in AWS if you only delete the stack.

[Troubleshoot]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}) · [Other labs]({{< relref "/docs/labs" >}})

### Advanced labs {#how-to-read-the-lab-files}

[Private S3 backend and artifacts]({{< relref "/docs/eks-labs/s3" >}}) · [Separate setup for Direct, native approval and OPA]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#how-to-read-the-lab-files)

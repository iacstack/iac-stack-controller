---
title: 3. Govern with OPA
weight: 30
aliases: ["/docs/tutorials/opa-governance/"]
---

Let the contents of the plan select one of three paths. A private bucket proceeds automatically, a public bucket is denied and a new VPC waits for human review.

## 1. Check EKS and the workflow

Complete [Prepare EKS for the labs]({{< relref "/docs/eks-labs" >}}). In the eks-lab working directory with the rendered files, check the context and read the manifest before submitting it.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-opa-aws
cat rendered/opa-s3-private.yaml
```

In `opa-s3-private.yaml`, `spec.workflowRef.name: governed-opa-aws` selects the alias registered in `controller-values.yaml`. Read s3.tf and vpc.tf in opa-workflow.yaml. They call terraform-aws-modules/s3-bucket/aws 4.1.2 and terraform-aws-modules/vpc/aws 5.19.0 using the hashicorp/aws provider. The stack name selects the root and inputs. policy.rego evaluates the resulting plan.

## 2. Submit the request

```bash
kubectl apply --dry-run=server -f rendered/opa-s3-private.yaml
kubectl apply -f rendered/opa-s3-private.yaml
kubectl -n platform-system get iacstack opa-s3-private -w
```

When the attempt appears, stop watching with Ctrl+C. Copy the name returned below and open that workflow in the Argo list.

```bash
STACK=opa-s3-private
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Read the plan in Argo

In the graph, open **Terraform-Plan → Artifacts → plan-review**. Check the resource address and proposed action. Open **Logs → main** for the full diff. Under **OPA-Governance-Review → Artifacts → policy-review**, match the plan fingerprint and read the decision. Both HTML files belong to the attempt you opened.

For the private bucket expect AutoApply and Verified. Check the four public access blocks. Then submit the public manifest.

```bash
aws s3api get-public-access-block --bucket "iacstack-opa-s3-private-$ACCOUNT-use1"
kubectl apply -f rendered/opa-s3-public.yaml
kubectl -n platform-system get iacstack opa-s3-public -w
```

Repeat the WF lookup in step 2 using STACK=opa-s3-public. Read Deny in policy-review. In the graph, policy-denied completes and apply is skipped. The technical Succeeded phase means the workflow enforced the denial. The stack reports Blocked / PolicyDenied. HeadBucket returned 404 in the lab. A 403 leaves existence undetermined.

![OPA denied the public plan]({{< site-asset "images/tutorials/opa-s3-deny.png" >}})

```bash
kubectl -n platform-system get iacstack opa-s3-public -o json | jq '.status'
aws s3api head-bucket --bucket "iacstack-opa-s3-public-$ACCOUNT-use1"
```

## 4. Review a VPC before creation

```bash
kubectl apply -f rendered/opa-vpc.yaml
kubectl -n platform-system get iacstack opa-vpc -w
```

Select the new attempt using STACK=opa-vpc. Verify VPC creation with CIDR 10.90.0.0/24 and the RequireApproval decision. Approve the plan as in the manual scenario. Wait for Verified / ManualApproval and query EC2. The manifest schedules DriftCheck every two minutes.

```bash
aws ec2 describe-vpcs --filters Name=tag:Name,Values=iacstack-opa-vpc \
  Name=tag:Project,Values=iacstack-lab --query 'Vpcs[].[VpcId,CidrBlock,State]'
```

[Customize Argo Workflows]({{< relref "/docs/argo-customization" >}}) · [Lab teardown]({{< relref "/docs/eks-labs/cleanup" >}})

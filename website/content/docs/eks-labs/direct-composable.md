---
title: Advanced composition — Direct · historical
weight: 51
---

> **Historical exercise.** Use the original lab files and setup. For a new EKS installation, follow the [S3 quickstart]({{< relref "/docs/eks-labs/s3" >}}). Keep the manifests, roles and cleanup steps for each lab separate.

**AWS sandbox · separate lab setup required · Set aside 10–15 min for the Security Group example.**

Apply the manifest prepared in the [EKS setup guide]({{< relref "/docs/eks-labs/manual-troubleshooting" >}}#how-to-read-the-lab-files). This scenario creates a security group in your sandbox VPC without waiting for human approval.

## 1. Submit and verify the stack

```bash
kubectl config current-context
kubectl apply --dry-run=server -f rendered/direct-stack.yaml
kubectl apply -f rendered/direct-stack.yaml
kubectl -n platform-system wait --for=condition=Ready iacstack/direct-apply-security-group --timeout=5m
kubectl -n platform-system get iacstack direct-apply-security-group
```

Verify the resource in AWS using the same sandbox session as setup:

```bash
bash lab-aws.sh ec2 describe-security-groups \
  --filters "Name=vpc-id,Values=$(cat rendered/vpc-id)" "Name=group-name,Values=iacstack-lab-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName,VpcId]' --output table
```

Expect one row for `iacstack-lab-sg`, with an `sg-…` ID and the lab VPC.

## 2. Clean up or explore

To remove the resource, follow the [Terraform cleanup]({{< relref "/docs/eks-labs/cleanup" >}}). The stack uses `Retain`: deleting just the CR does not remove the security group. Keep the cluster, runner access and state until you verify deletion.

Want to review the plan before apply? See the [approval scenario]({{< relref "/docs/eks-labs/manual-approval" >}}).

## How intent reaches Terraform

**Request:** [direct-stack.yaml]({{< site-asset "examples/eks-lab/direct-stack.yaml" >}}) · **Alias registration:** [controller-values.yaml]({{< site-asset "examples/eks-lab/controller-values.yaml" >}}) · **Full pipeline:** [direct.yaml]({{< site-asset "examples/eks-lab/workflows/direct.yaml" >}}).

In the `WorkflowTemplate` named `iacstack-direct-aws-sg`, `entrypoint: pipeline` calls **Validate → Plan → Apply**. Validate checks the Terraform configuration; Plan writes the proposed changes to the log and saves the plan for Apply. If there are changes, Argo goes straight to Apply. There is no HTML report, OPA, or approval pause.

Plan and Apply still use the controller’s execution authorization to bind the run to the saved plan. This happens automatically without a human decision. The runner publishes `execution-result`, which the controller reads to update the stack.

### Follow the intent into Terraform

In `rendered/direct-stack.yaml`, `sourceRef` declares the repository, path and revision; in this example `version: v4.13.0` selects a tag. `workflowRef.name` selects a registered workflow. `inputs` is a map the workflow interprets. Follow the `plan` step in `workflows/direct.yaml` to `scripts/security-group/plan.sh` and look for `iacstack intent read`: it reads the intent passed to the runner.

The example uses the community module `terraform-aws-modules/security-group/aws` and HashiCorp's `hashicorp/aws` provider. In the CR, `spec.inputs.vpc_id` is the value that reaches the module. This is the rendered manifest with an illustrative VPC ID:

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: direct-apply-security-group
  namespace: platform-system
spec:
  sourceRef:
    repository: https://github.com/terraform-aws-modules/terraform-aws-security-group.git
    path: examples/complete
    version: v4.13.0
  workflowRef:
    name: direct-aws-sg
  inputs:
    vpc_id: "vpc-0123456789abcdef0"
  lifecycle:
    deletionPolicy: Retain
```

In the `plan` step of the direct workflow, the runner reads `.intent.inputs.vpc_id`, checks it against the allowed sandbox VPC, and exports `TF_VAR_vpc_id`. The Terraform root in `terraform/security-group/main.tf` passes `var.vpc_id` to the module. The controller forwards the inputs; the workflow defines how they map to Terraform variables.

To use your own module, set `sourceRef` to your repository, path and revision, and select a WorkflowTemplate that accepts it. That workflow can map your `spec.inputs` to Terraform variables and use your runner, backend and permissions. The lab template deliberately checks the repository, path and stack names, so editing only `sourceRef` won't work with this specific template. See [Bring your own pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}) for an adaptable example.

---
title: 1. Apply a security group directly
weight: 10
aliases: ["/docs/tutorials/direct-apply/"]
---

Create an empty security group in the lab VPC. Watch Terraform propose one resource and Argo automatically proceed to apply.

## 1. Check EKS and the workflow

Complete [Prepare EKS for the labs]({{< relref "/docs/eks-labs" >}}). In the eks-lab working directory with the rendered files, check the context and read the manifest before submitting it.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-aws-sg
cat rendered/direct-stack.yaml
```


![Terraform execution flow]({{< site-asset "diagrams/workflow-direct.en.svg" >}})

### Where is this scenario’s pipeline?

**Request:** [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/direct-stack.yaml) · **Alias registration:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/controller-values.yaml#L21) · **Full pipeline:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Open the full pipeline link. In `steps`, start with `plan`, `policy`, `governance-review` and `progress`. These save the plan, evaluate policy, publish the review and report progress. Read the `when` on `manual-approval`. It opens the gate only for RequireApproval. Here the decision is AutoApply.

**Trace the result back to the stack.** The [authorize](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L442) step can finish a denial with `iacstack result --outcome Blocked` or request authorization for the plan. In [apply](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L536), the runner claims authorization, applies the saved plan and reports `Verified` after verification. The alias maps the `execution-result` output to the result the controller reads.

### Follow the intent into Terraform

In `rendered/direct-stack.yaml`, `sourceRef` declares the repository, path and revision; in this example `version: v4.13.0` selects a tag. `workflowRef.name` selects a registered workflow. `inputs` is a map the workflow interprets. In `sg-workflow.yaml`, find `iacstack intent read` in the `plan` step: it reads the intent passed to the runner.

The example uses the community module `terraform-aws-modules/security-group/aws` and HashiCorp's `hashicorp/aws` provider. In the CR, `spec.inputs.vpc_id` is the value that reaches the module. `policy_mode: auto` also comes from the CR but is used by the approval policy. This is the rendered manifest with an illustrative VPC ID:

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
    name: governed-aws-sg
  inputs:
    vpc_id: "vpc-0123456789abcdef0"
    policy_mode: auto
  lifecycle:
    deletionPolicy: Retain
```

In the `plan` step of `sg-workflow.yaml`, the runner reads `.intent.inputs.vpc_id`, checks it against the allowed sandbox VPC, and exports `TF_VAR_vpc_id`. The Terraform root in the same YAML passes `var.vpc_id` to the module. The controller forwards the inputs; the workflow defines how they map to Terraform variables.

To use your own module, set `sourceRef` to your repository, path and revision, and select a WorkflowTemplate that accepts it. That workflow can map your `spec.inputs` to Terraform variables and use your runner, backend and permissions. The lab template deliberately checks the repository, path and stack names, so editing only `sourceRef` won't work with this specific template. See [Bring your own pipeline]({{< relref "/docs/tutorials/bring-your-own" >}}) for an adaptable example.

## 2. Submit the request

```bash
kubectl apply --dry-run=server -f rendered/direct-stack.yaml
kubectl apply -f rendered/direct-stack.yaml
kubectl -n platform-system get iacstack direct-apply-security-group -w
```

When the attempt appears, stop watching with Ctrl+C. Copy the name returned below and open that workflow in the Argo list.

```bash
STACK=direct-apply-security-group
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Read the plan in Argo

In the graph, open **Terraform-Plan → Artifacts → plan-review**. Check the resource address and proposed action. Open **Logs → main** for the full diff. Under **OPA-Governance-Review → Artifacts → policy-review**, match the plan fingerprint and read the decision. Both HTML files belong to the attempt you opened.

![One SG proposed for creation]({{< site-asset "images/tutorials/direct-sg-plan.png" >}})

For the first creation, look for one addition and AutoApply. The gate is skipped and the workflow checks authorization and claim before applying the saved plan. The report remains available after completion.

## 4. Verify the effect in AWS

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" \
  "Name=group-name,Values=iacstack-lab-sg" --query 'SecurityGroups[].[GroupId,GroupName]' --output table
```

Acceptance is Verified and one SG with the name in the query. A rejected first plan leaves the target absent.

[2. Apply with approval]({{< relref "/docs/eks-labs/manual-approval" >}}) · [Lab teardown]({{< relref "/docs/eks-labs/cleanup" >}})

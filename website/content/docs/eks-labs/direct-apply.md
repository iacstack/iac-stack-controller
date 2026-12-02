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

In `direct-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` selects the alias registered in `controller-values.yaml`. In `spec.sourceRef`, tag v4.13.0 identifies the community terraform-aws-modules/security-group/aws module. HashiCorp maintains the hashicorp/aws provider. The runner resolves the upstream revision and uses the Terraform root in the sg-workflow.yaml ConfigMap to pass the VPC ID and pin the module version.

The field `spec.inputs.policy_mode: auto` tells the simple policy to proceed automatically for an allowed creation.

![Terraform execution flow]({{< site-asset "diagrams/workflow-direct.en.svg" >}})

### Where is this scenario’s pipeline?

**Request:** [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/direct-stack.yaml) · **Alias registration:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/controller-values.yaml#L21) · **Full pipeline:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Open the full pipeline link. In `steps`, start with `plan`, `policy`, `governance-review` and `progress`. These save the plan, evaluate policy, publish the review and report progress. Read the `when` on `manual-approval`. It opens the gate only for RequireApproval. Here the decision is AutoApply.

**Trace the result back to the stack.** The [authorize](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L442) step can finish a denial with `iacstack result --outcome Blocked` or request authorization for the plan. In [apply](https://github.com/iacstack/iac-stack-controller/blob/0dbdfae0acc243f0ad529969bdc6f04dfd564eb7/website/static/examples/eks-lab/sg-workflow.yaml#L536), the runner claims authorization, applies the saved plan and reports `Verified` after verification. The alias maps the `execution-result` output to the result the controller reads.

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

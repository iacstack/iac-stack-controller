---
title: 2. Apply with approval
weight: 20
aliases: ["/docs/tutorials/manual-approval/"]
---

Create a second security group in the same VPC. This time Terraform prepares the plan and waits for your decision in Argo before creating the resource.

## 1. Check EKS and the workflow

Complete [Prepare EKS for the labs]({{< relref "/docs/eks-labs" >}}). In the eks-lab working directory with the rendered files, check the context and read the manifest before submitting it.

```bash
kubectl config current-context
kubectl -n argo-workflows get workflowtemplate iacstack-governed-aws-sg
cat rendered/manual-stack.yaml
```

In `manual-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` selects the alias registered in `controller-values.yaml`. In `spec.sourceRef`, tag v4.13.0 identifies the community terraform-aws-modules/security-group/aws module. HashiCorp maintains the hashicorp/aws provider. The runner resolves the upstream revision and uses the Terraform root in the sg-workflow.yaml ConfigMap to pass the VPC ID from `spec.inputs.vpc_id` to the module and pin the module version.

The field `spec.inputs.policy_mode: manual` makes the policy return RequireApproval for this creation. The template keeps the same plan and review steps and opens a gate.

![Terraform execution flow]({{< site-asset "diagrams/workflow-manual.en.svg" >}})

### Where is this scenario’s pipeline?

**Request:** [manual-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/manual-stack.yaml) · **Alias registration:** [controller-values.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/controller-values.yaml#L21) · **Full pipeline:** [sg-workflow.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L150).

Compare the manual manifest with the [direct-stack.yaml](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/direct-stack.yaml). Both select the same WorkflowTemplate. With `policy_mode: manual`, the SG policy routes a creation to RequireApproval. Find `manual-approval` in the pipeline steps. Its `when` determines whether the step runs, and `template: approval` points to the form. After resume, `authorize` receives Decision, Change-Ticket and Review-Comments before requesting authorization.

**Trace the result back to the stack.** The [authorize](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L442) step can finish a denial with `iacstack result --outcome Blocked` or request authorization for the plan. In [apply](https://github.com/iacstack/iac-stack-controller/blob/079d3162cea2e6d64825a4bb5f5f1cf67bf8522d/website/static/examples/eks-lab/sg-workflow.yaml#L536), the runner claims authorization, applies the saved plan and reports `Verified` after verification. The alias maps the `execution-result` output to the result the controller reads.

## 2. Submit the request

```bash
kubectl apply --dry-run=server -f rendered/manual-stack.yaml
kubectl apply -f rendered/manual-stack.yaml
kubectl -n platform-system get iacstack manual-approval-security-group -w
```

When the attempt appears, stop watching with Ctrl+C. Copy the name returned below and open that workflow in the Argo list.

```bash
STACK=manual-approval-security-group
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

## 3. Read the plan in Argo

In the graph, open **Terraform-Plan → Artifacts → plan-review**. Check the resource address and proposed action. Open **Logs → main** for the full diff. Under **OPA-Governance-Review → Artifacts → policy-review**, match the plan fingerprint and read the decision. Both HTML files belong to the attempt you opened.

![Approval suspended after report generation]({{< site-asset "images/tutorials/manual-sg-graph.png" >}})

## 4. Reject the first plan

Wait for **Manual-Approval** to pause. Before choosing a decision, query AWS from the shell you used for setup. Expect `[]`. If the group already exists, stop and check the account, VPC and previous lab runs.

```bash
aws ec2 describe-security-groups --region us-east-1 \
  --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

Open **Manual-Approval → Resume**, choose **Reject** and confirm. Wait for the Workflow to finish. Check that the stack reports `Blocked` with reason `ApprovalRejected`, **Terraform-Apply** was skipped, and AWS still returns `[]`.

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --region us-east-1 \
  --filters "Name=vpc-id,Values=$VPC" "Name=group-name,Values=iacstack-lab-manual-sg" \
  --query 'SecurityGroups[].[GroupId,GroupName]' --output json
```

## 5. Change the form in the same EKS cluster

In `rendered/sg-workflow.yaml`, find `spec.templates` → `approval` → input `Change-Ticket`. Change only its `description`, for example to `Sandbox lab: enter a sample ticket such as CHG0001234.` Keep the parameter name and approval rules unchanged. Apply the updated template:

```bash
kubectl apply --dry-run=server -f rendered/sg-workflow.yaml &&
  kubectl apply -f rendered/sg-workflow.yaml
```

Only after the first attempt has ended in `ApprovalRejected` and AWS returned `[]`, recreate the IaCStack to get a fresh attempt. This lab uses `deletionPolicy: Retain`; deleting this declaration doesn't delete AWS resources. Keep the original stack name.

```bash
kubectl -n platform-system delete iacstack "$STACK" --wait=true &&
  kubectl apply -f rendered/manual-stack.yaml
```

After the controller schedules the new attempt, run:

```bash
WF=$(kubectl -n platform-system get iacstack "$STACK" -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF"
```

Open this new Workflow in Argo, review its own plan and policy reports, and check for your edited description under **Manual-Approval → Resume**.

![Decision, ticket and comment fields]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 6. Approve and verify the new plan

Choose **Approve**, enter a sample ticket such as `CHG0001234` and a review comment, then confirm. The workflow validates the fields after resuming. Wait for it to finish and rerun the stack and AWS queries in step 4. Expect `Verified` and exactly one security group named `iacstack-lab-manual-sg`.

In the same YAML, follow the request and response: `plan` passes `intent` to the runner, where `iacstack intent read` reads it. `authorize` reports a rejection or requests authorization. `apply` claims authorization, applies the saved plan and invokes `iacstack result`. Argo publishes the global `execution-result` output, which the alias in `controller-values.yaml` maps for the controller to read. Changing the approval form didn't need to change this contract.

Next: [3. Govern with OPA]({{< relref "/docs/eks-labs/opa-governance" >}}). To change labels, reports or the form, see [Customize Argo Workflows]({{< relref "/docs/argo-customization" >}}). To change result reporting or use another runner, see the [execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}). [Clean up the lab]({{< relref "/docs/eks-labs/cleanup" >}}).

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

In `manual-stack.yaml`, `spec.workflowRef.name: governed-aws-sg` selects the alias registered in `controller-values.yaml`. In `spec.sourceRef`, tag v4.13.0 identifies the community terraform-aws-modules/security-group/aws module. HashiCorp maintains the hashicorp/aws provider. The runner resolves the upstream revision and uses the Terraform root in the sg-workflow.yaml ConfigMap to pass the VPC ID and pin the module version.

The field `spec.inputs.policy_mode: manual` makes the policy return RequireApproval for this creation. The template keeps the same plan and review steps and opens a gate.

![Terraform execution flow]({{< site-asset "diagrams/workflow-manual.en.svg" >}})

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

While manual-approval waits, the EC2 query in the next step should return an empty list for this new SG. Open the node, choose Resume, select Decision = Approve, enter Change-Ticket and Review-Comments, then confirm. Reject ends the attempt with Blocked/ApprovalRejected. Field validation runs after resume.

![Decision, ticket and comment fields]({{< site-asset "images/tutorials/manual-sg-gate.png" >}})

## 4. Verify the effect in AWS

```bash
kubectl -n platform-system get iacstack "$STACK" -o json | jq '.status'
aws ec2 describe-security-groups --filters "Name=vpc-id,Values=$VPC" \
  "Name=group-name,Values=iacstack-lab-manual-sg" --query 'SecurityGroups[].[GroupId,GroupName]' --output table
```

Acceptance is Verified and one SG with the name in the query. A rejected first plan leaves the target absent.

[3. Govern with OPA]({{< relref "/docs/eks-labs/opa-governance" >}}) · [Lab teardown]({{< relref "/docs/eks-labs/cleanup" >}})

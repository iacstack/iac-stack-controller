---
title: Workflow with Infracost review
weight: 50
---

Add a cost estimate to the same execution that produced the plan. This plan-only lab compares two sizes of a gp3 EBS volume. It makes no infrastructure changes.

![Plan, cost comparison, review, and the plan-only or apply path]({{< site-asset "diagrams/workflow-infracost.en.svg" >}})

## 1. Generate the baseline plan

Use the [EBS plan fixture]({{< site-asset "examples/aws-review/main.tf" >}}) as `main.tf` in a new directory. Install Terraform and Infracost CLI 2.4.2 or later. The AWS settings are dummy values for local planning. Stop at plan and cost review.

```bash
terraform init -input=false
terraform validate
terraform plan -input=false -out=review.tfplan
terraform show -json review.tfplan > review.plan.json
```


## 2. Compare the monthly estimates


```bash
infracost auth login
infracost scan review.plan.json --json > cost-20.json
infracost inspect --file cost-20.json --summary

terraform plan -input=false -var=volume_size_gib=40 -out=review-40.tfplan
terraform show -json review-40.tfplan > review-40.plan.json
infracost scan review-40.plan.json --json > cost-40.json
infracost inspect --file cost-40.json --summary
```

Compare the estimate for the proposed 20 GiB and 40 GiB volumes. The difference between these two hypothetical plans is the example cost delta. In a live workflow, compare the intended change with the existing baseline. Report assumptions, unsupported resources, and pricing or coverage limitations.

## 3. Connect the cost report to the approval

Apply the [Argo analysis templates]({{< site-asset "examples/aws-review/review-steps.yaml" >}}) in your workflow namespace and call the `infracost` template through `templateRef`. Pass the plan JSON artifact and a pinned runner image with the CLI. Provide `infracost/token` through a Secret for non-interactive authentication. Show the cost summary alongside the plan and make the detailed JSON available to the approver. A missing required report must stop the approval path.

For a steps-based workflow with a `plan` step that exposes a `plan-json` artifact, insert this step after the plan. Replace the image placeholder with your pinned image.

```yaml
- - name: infracost-review
    templateRef:
      name: iacstack-plan-review
      template: infracost
    arguments:
      parameters:
        - name: image
          value: INFRACOST_IMAGE
      artifacts:
        - name: plan-json
          from: "{{steps.plan.outputs.artifacts.plan-json}}"
```

For a plan-only workflow, end after the review. In an apply-capable workflow, submit an approval for the exact plan, authorize and claim the execution, then apply only the saved binary plan. The analysis template attaches the cost evidence to the run. The workflow owns the approval and apply.

[Infracost CLI](https://www.infracost.io/docs/features/cli_commands/) · [Execution contract]({{< relref "/docs/reference/execution-contract" >}})

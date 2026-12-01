---
title: Workflow with Checkov security review
weight: 40
---

Scan the Terraform plan before approval. This example keeps the full report with the Argo run and makes the blocking decision explicit.

![Checkov scan and policy decision before approval and apply]({{< site-asset "diagrams/workflow-checkov.en.svg" >}})

## 1. Generate a plan with a known finding

In a new working directory save the [EBS plan fixture]({{< site-asset "examples/aws-review/main.tf" >}}) as `main.tf` and [checkov-report.sh]({{< site-asset "examples/scripts/checkov-report.sh" >}}). Install Terraform, Checkov and jq. This fixture uses dummy provider credentials and is for plan review. Do not run apply on this fixture.

```bash
terraform init -input=false
terraform validate
terraform plan -input=false -out=review.tfplan
terraform show -json review.tfplan > review.plan.json
```

The plan describes a gp3 EBS volume with encryption disabled.

## 2. Compare advisory and blocking policies


```bash
bash checkov-report.sh review.plan.json checkov-report.json
jq '[.results.failed_checks[] | {check_id, check_name, resource}]' checkov-report.json
jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' checkov-report.json
```

The report should include the encryption finding `CKV_AWS_3`. In advisory mode, publish the report and continue to human review. In blocking mode, that check makes the last command return a nonzero status. Generate and scan the corrected plan, without applying it:

```bash
terraform plan -input=false -var=volume_encrypted=true -out=encrypted.tfplan
terraform show -json encrypted.tfplan > encrypted.plan.json
bash checkov-report.sh encrypted.plan.json encrypted-report.json
jq -e 'all(.results.failed_checks[]; .check_id != "CKV_AWS_3")' encrypted-report.json
```

The final command must return zero for this specific encryption gate. Other findings may remain.

## 3. Add the review step to your workflow

Apply the [Argo analysis templates]({{< site-asset "examples/aws-review/review-steps.yaml" >}}) in your workflow namespace and call template `checkov` using `templateRef`. Pass the JSON artifact from the plan step and a pinned image containing Checkov and jq. Leave `block-check` empty for advisory mode or pass `CKV_AWS_3` to make the output `security-blocked` true when it fails. Use that output to select **Blocked** or **Review**, and keep the report available in the run either way. Scanner or report-generation errors fail the step.

For a steps-based workflow with a `plan` step that exposes a `plan-json` artifact, insert this step after the plan. Replace the image placeholder with your pinned image.

```yaml
- - name: checkov-review
    templateRef:
      name: iacstack-plan-review
      template: checkov
    arguments:
      parameters:
        - name: image
          value: CHECKOV_JQ_IMAGE
      artifacts:
        - name: plan-json
          from: "{{steps.plan.outputs.artifacts.plan-json}}"
```

At approval, show the plan summary, findings count, and the report for the same attempt. On approval, authorize and apply the binary plan associated with that report. The example supplies the analysis template. It plugs into the plan, approval, and apply steps of your workflow.

[Checkov plan scanning](https://www.checkov.io/7.Scan%20Examples/Terraform%20Plan%20Scanning.html) · [Execution contract]({{< relref "/docs/reference/execution-contract" >}})

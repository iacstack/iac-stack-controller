# EKS adoption exercise: AWS Samples Terraform Reusable Workflow

**Question:** Can a platform team keep the core of an existing GitHub Actions
pipeline when it moves execution into IaC Stack Controller?

Reference: [AWS Samples Terraform Reusable Workflow v2.0.0, pinned source](https://github.com/aws-samples/aws-terraform-reusable-workflow/blob/96c0109570cc967e77f34c7d1c6669f29fdd94f9/.github/workflows/terraform-reusable.yml).
This is an independently written adaptation of an AWS-maintained reference,
not a claim about an internal AWS production pipeline. It does not download
or execute any upstream workflow or composite action.

## Read the workflow

Open [workflow.yaml](workflow.yaml). This is the actual Argo
`WorkflowTemplate`, not a render recipe. The normal flow is:

`validate → plan → seal-plan-bundle → approval → verify-plan-bundle → authorize → apply`

| From the GitHub Actions workflow | In this fixture |
|---|---|
| Job steps and reusable Terraform actions | Keep the Terraform commands in the runner. The checked-in workflow calls the lab's existing validate, plan and apply scripts. The runner's image version replaces installing the CLI each job. |
| Checkout and working directory | The stack's pinned source determines both. The controller sends the execution intent; the workflow checks out that exact revision. |
| Apply only on exit code 2, after the GitHub Environment gate | A no-change plan returns without an apply; a changed plan goes to the approval gate. For the EKS exercise use managed approval and an operator identity with approval permission. The environment gate for starting the AWS lab is separate and does not approve an IaCStack change. |
| Encrypted saved-plan and lockfile download by a separate job | Use a workflow-specific private S3 workspace in EKS, with no PVC. The separate Kind transport may use a local PVC. Seal their hashes before presenting the review and verify them before authorization. The existing plan identity also binds the binary to the source, target and intent. The review diff is a separate private artifact, not the binary. |
| GitHub OIDC credentials for plan and apply | Kubernetes service account and EKS Pod Identity for this lab's runner, S3 for state and Argo review artifacts. It does not reproduce separate read-only plan and write-capable apply identities. Those would need separate templates/identities and a separate access test. |
| GitHub job and deployment status | IaCStack status plus the Argo execution and node identities. The runner reports the outcome through the controller contract. |

To add a check, put the step where it belongs in the YAML. For example,
`verify-plan-bundle` is deliberately after the human gate but before technical
authorization. A failing check never reaches Apply. The checksum proves that
the saved files in the workflow did not change accidentally between steps; it
is not a signature or a boundary against an actor who can write both the files
and the manifest.

This exercise does not port PR comments, ephemeral GitHub tfvars, private module
authentication, optional upstream Terraform tests, hosted backends or
deployment reporting. It deliberately avoids production resources, AWS
credentials in artifacts, and public plan output. It uses a lab-specific stack
and resource fixture, not the upstream module or state.

## Acceptance and migration notes

- Confirm the named bundle-sealing node completed, the approval gate is waiting,
  and no Apply pod has executed.
- Review the private diff; approve or reject via the IaC Stack terminal flow.
- For an approval, confirm the named verification node completed before
  technical authorization and Apply. Verify the expected ConfigMap and real S3 state, not just the green workflow status. The separate AWS state case provisions a disposable security group.
- For a rejection, confirm that no Apply ran and the target did not change.
- Run the offline checks below to prove the fixture refuses a changed saved
  plan or dependency lockfile before technical authorization. This is an
  offline guard test, not a claim that EKS fault injection ran.
- Record the candidate revision and image digest, each mapped integration,
  the assertions that passed or failed, and the gaps above. In the public
  GitHub summary use only stage names, durations and verdicts. Keep the plan,
  state, private artifact paths, raw pod and workflow logs in the lab's private
  storage. Classify follow-ups by workflow porting, runner/identity, or
  controller contract.

```bash
python3 tests/eks/adoption/test_fixture.py
argo lint --offline --strict tests/eks/adoption/workflow.yaml
```

The local checks require PyYAML, Bash, Git and GNU coreutils; lint requires the
Argo CLI. The actual EKS verdict is separate and must come from an authorized
lab run.

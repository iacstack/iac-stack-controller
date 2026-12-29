# Workflow examples

One controller can coordinate Argo WorkflowTemplates and Tekton Pipelines. [Choose a reusable Terraform or Ansible profile](https://iacstack.io/docs/reference/workflows/). Runners are replaceable examples. The table below covers separate Argo exercises. Select a registered alias for each stack using `spec.workflowRef.name`. These labs include existing manifests with their own version and approval prerequisites. Start with the [Manual approval learning path](https://iacstack.io/docs/getting-started/manual-quickstart/). Direct and OPA remain available as alternative scenarios.

| Scenario | What you'll see | Kind | EKS |
| --- | --- | --- | --- |
| Direct apply | Validate, plan, and apply without an approval or policy gate. | [Direct apply](https://iacstack.io/docs/kind-labs/direct-apply/) | [Direct apply](https://iacstack.io/docs/eks-labs/direct-apply/) |
| Manual approval | Pause after plan so a reviewer can approve or reject. No OPA. | [Manual approval](https://iacstack.io/docs/kind-labs/#1-manual-approval) | [Manual approval](https://iacstack.io/docs/eks-labs/manual-approval/) |
| OPA governance | Evaluate the plan against a Rego policy and act on the decision. | [OPA governance](https://iacstack.io/docs/kind-labs/#2-opa-governance) | [OPA governance](https://iacstack.io/docs/eks-labs/opa-governance/) |

## Direct apply (alternative)

The workflow validates, plans, and applies with no policy decision or human approval. The [quickstart bundle](../website/static/examples/quickstart/) contains the stack, alias values, and workflow files. The [Kind drift exercise](https://iacstack.io/docs/kind-labs/#3-change-a-configmap-outside-the-workflow) shows what happens when you edit the managed ConfigMap outside the workflow.

## Manual approval (recommended learning scenario)

The [managed approval configuration reference](managed-approval.md) uses the separate [composable manual template](../examples/composable-pipeline/manual/workflow.yaml). Its managed mode requires explicit configuration; it does not turn the legacy labs into managed workflows. The [Kind manual template](../website/static/examples/kind-lab/manual-workflow.yaml) pauses after plan without running OPA. The reviewer accepts or rejects the change. If technical authorization is configured, the workflow also must obtain and claim authorization for the active attempt before apply. Human approval and controller authorization are separate.

## OPA governance (advanced)

The workflow evaluates a plan with Rego. Depending on the policy and template, it can apply automatically, pause for a reviewer, or block the change. The [Kind governance bundle](../website/static/examples/consumer/) demonstrates allow and deny. The [EKS lab](https://iacstack.io/docs/eks-labs/opa-governance/) shows the plan and policy reports separately.

![Governed execution example](diagrams/execute-selected-workflow.svg)

## Additional plan-only examples

The [acceptance suite](../tests/acceptance/README.md) retains Checkov security analysis and Infracost estimates. They illustrate optional stages, not additional end-to-end apply labs.

## Bring your own workflow

Choose your runner, scripts, and optional gates in a team-owned template. Register the alias and use the execution CLI or the contract directly to publish the resolved source and result. Protect plans and state, and apply the same plan the reviewer approved.

[Create or adapt a workflow](https://iacstack.io/docs/tutorials/create-workflow/) · [Execution contract](iacstack-execution-contract.md) · [Architecture](architecture.md) · [Concepts](concepts.md) · [Source checkout tests](development-quickstart.md)

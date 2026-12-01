# Workflow examples

A single controller can coordinate workflows with different execution and governance rules. Register a WorkflowTemplate and ServiceAccount with the controller, then select its alias with `spec.workflowRef.name` in your `IaCStack`. The aliases below are the tutorial names. These walkthroughs describe their intended behavior. The runnable tutorial manifests are planned. The [development quickstart](getting-started.md#try-the-source-checkout) includes the existing Kind harness for direct and governed test cases.

## 1. Direct apply

1. Register the `direct` workflow for a disposable namespace with controller authorization disabled.
2. Create a stack that points to a small module, such as a ConfigMap. Watch validate, plan, and apply in Argo.
3. Change a stack input. Check the new execution, the stack result, and the updated ConfigMap.

This is the first tutorial. The workflow maintains state between runs and uses the same declared stack for subsequent reconciliations.

## 2. Manual approval

1. Register `manual-approval` with controller authorization enabled and submit a change.
2. Wait for Argo to pause after plan. Open the plan summary and choose **Approve** or **Reject**.
3. Verify that an approved attempt obtains and claims authorization before applying the reviewed plan. A rejected attempt reports its outcome and preserves the target.

Human approval decides whether the change is acceptable. Controller authorization confirms that the attempt can still apply the current intent.

## 3. OPA governance

1. Register `opa-governed` and run validate, plan, and policy evaluation.
2. Exercise one change for each policy decision. `AutoApply` proceeds to authorization and apply, `ManualApproval` pauses for a reviewer, and `Reject` blocks the attempt.
3. Change a managed ConfigMap outside the stack. Observe a scheduled drift check under a policy that allows automatic remediation. Repeat using a policy that requires approval, and check that the target changes back only after approval.

![Governed execution example](diagrams/execute-selected-workflow.svg)

The workflow publishes the resolved source and target binding before requesting authorization. For eligible attempts, the controller grants authorization and the workflow claims it before applying. The controller records the result and the workflow owns the policy decision.

## 4. Checkov security review

1. Run validate and plan, then scan the resulting plan with Checkov.
2. Publish a summary for the approval step and keep the full report as an artifact. Try an informational policy first, then a blocking policy using selected checks or severity where supported.
3. Verify that a blocked plan leaves the target unchanged. In the informational path, review the findings, approve, and obtain controller authorization before apply.

## 5. Infracost review

1. Run validate and plan using a fixture with resources for which Infracost can estimate prices.
2. Publish the monthly estimate and delta, plus the assumptions and coverage limitations. Link the detailed report from the workflow.
3. Review the estimate against the same plan. Use a plan-only variant to explore the cost report without provisioning. When demonstrating apply, approve the reviewed plan and obtain controller authorization first.

## Bring your own workflow

Start from a template your platform team owns and choose the runner image, IaC tool, policy and approval steps appropriate to your environment. Configure the registered alias and use the execution CLI or the contract directly to publish the resolved source, progress, and result. Keep plans and state in protected storage and apply the same plan that reviewers approved.

[Execution CLI design](design/execution-cli.md) · [Architecture](architecture.md) · [Concepts](concepts.md)

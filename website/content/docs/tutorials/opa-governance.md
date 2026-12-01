---
title: OPA governance
weight: 30
---

1. Register `opa-governed` and run validate, plan, and policy evaluation.
2. Exercise one change for each policy decision. `AutoApply` proceeds to authorization and apply, `ManualApproval` pauses for a reviewer, and `Reject` blocks the attempt.
3. Change a managed ConfigMap outside the stack. Observe a scheduled drift check under a policy that allows automatic remediation. Repeat using a policy that requires approval, and check that the target changes back only after approval.

[Governed workflow diagram](https://github.com/iacstack/iac-stack-controller/blob/main/docs/diagrams/execute-selected-workflow.svg)

The workflow publishes the resolved source and target binding before requesting authorization. For eligible attempts, the controller grants authorization and the workflow claims it before applying. The controller records the result and the workflow owns the policy decision.

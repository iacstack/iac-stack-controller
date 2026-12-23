---
title: Bring a Shell or CLI routine
description: Turn an existing operations script into a repeatable, diagnosable workflow.
weight: 64
---

Put the routine in your own runner or Git repository. IaC Stack decides when to request reconciliation; your Argo workflow decides how to run and verify the operation. The script does not have to use Terraform or keep a Terraform state.

1. **Start with read-only evidence.** In a sandbox, run an AWS CLI inventory or a Kubernetes query and save a sanitized report. Use a dedicated ServiceAccount and scope access to the test account, namespace, and resources.
2. **Make the mutation explicit.** If you later add an action like start/stop, use an allowlisted target, check the current state first, make repeat runs harmless, and require the approvals appropriate for the action. Verify the postcondition. Do not log credentials or put signed URLs in stack status.
3. **Use a registered workflow.** Connect the inputs and results to the execution contract. An on-demand request or cron check starts reconciliation; neither authorizes a mutation. The workflow still applies policy and records the outcome. Make sure the workflow's reconciliation path performs the intended operation rather than assuming a trigger itself is a script scheduler.

These are integration patterns, not evidence that an AWS SSM or CLI mutation was qualified for this release.

To follow a start with SSM-based configuration, see [the EC2, EventBridge, and Ansible example]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

**Next:** [Schedule or request reconciliation on Kubernetes]({{< relref "/docs/tutorials/reconciliation-triggers" >}}).

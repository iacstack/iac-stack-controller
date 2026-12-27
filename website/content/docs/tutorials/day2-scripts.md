---
title: Bring a Shell or CLI routine
description: Turn an existing operations script into a repeatable, diagnosable workflow.
weight: 64
---

Keep the script in Git or in your runner. IaC Stack coordinates the request. Your workflow runs the command, verifies its effect and publishes the outcome. A shell task can work without Terraform state.

1. **Start with read-only evidence.** In a sandbox, run an AWS CLI inventory or a Kubernetes query and save a sanitized report. Use a dedicated ServiceAccount and scope access to the test account, namespace, and resources.
2. **Make the mutation explicit.** If you later add an action like start/stop, use an allowlisted target, check the current state first, make repeat runs harmless, and require the approvals appropriate for the action. Verify the postcondition. Do not log credentials or put signed URLs in stack status.
3. **Use a registered workflow.** Connect the inputs and results to the execution contract. An on-demand request or cron check starts reconciliation; neither authorizes a mutation. The workflow still applies policy and records the outcome. Make sure the workflow's reconciliation path performs the intended operation rather than assuming a trigger itself is a script scheduler.

## Choose a trigger

For a recurring check on a `Continuous` stack, use an [interval or cron schedule]({{< relref "/docs/tutorials/reconciliation-triggers" >}}). For a one-off task on an `OnDemand` stack, submit a [RunRequest]({{< relref "/docs/reference/run-requests" >}}). An external scheduler can send one request per operation. Put the start, stop and verification logic in the workflow.

## Cloud CLI inventory {#cloud-cli}

Build a [custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) with Bash and the AWS CLI or Azure CLI. With a read-only identity scoped to a test account or resource group, list the selected VMs, check the requested scope and report the count. Keep the detailed inventory private. Your platform supplies the CLI, credentials and workflow.

## Scale a test Deployment {#scale}

For a Deployment managed by this workflow, keep the daytime replica count in versioned configuration. Allow only approved namespaces and names. Have an external scheduler request a scale-down after hours and a restore in the morning. Verify the observed replica count, and check readiness after restoring. Coordinate with autoscalers and GitOps so only one system controls replicas.

These are integration patterns, not evidence that an AWS SSM or CLI mutation was qualified for this release.

To follow a start with SSM-based configuration, see [the EC2, EventBridge, and Ansible example]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

**Next:** [Schedule or request reconciliation on Kubernetes]({{< relref "/docs/tutorials/reconciliation-triggers" >}}).

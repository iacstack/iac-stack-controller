---
title: Run an existing Ansible playbook
description: Bring a playbook and its inventory into an IaC Stack workflow without rewriting them.
weight: 62
---

[Try Kind + Ansible first]({{< relref "/docs/getting-started/ansible-kind" >}}) with Argo or Tekton. This guide covers an existing project.

The controller does not run Ansible itself. Use an Argo WorkflowTemplate with a runner that packages Ansible and the collections your playbook needs. Register the template as an alias, then select it with `spec.workflowRef.name` in the stack.

1. **Choose an owned test target.** Keep the playbook and inventory in Git. Have the workflow resolve a reviewed revision and an explicit target from the stack inputs; do not accept arbitrary inventories or credentials from those inputs.
2. **Give the runner its own identity.** A Kubernetes playbook gets only the ServiceAccount permissions for the target namespace. A remote playbook needs credentials for its configured transport and targets, separate from the controller.
3. **Run and verify.** In the WorkflowTemplate, run the playbook, then verify the expected configuration (for example, an HTTP response from Nginx). A second run is a useful idempotence check. Ansible check mode is not a Terraform plan; don't use it as proof that Apply cannot change anything.
4. **Report the outcome.** Keep approval and verification explicit. Report the execution result using the IaC Stack contract; an Ansible exit code by itself is not the controller's result. A failed verification must not report success.

You can keep provisioning and configuration as separate stacks. A dependency can order them; provide the configuration workflow with the exact target through a trusted output or inventory. Do not point both workflows at the same state writer.

## Typed inputs in the local lab

In v0.8.5, the projection in `labs/ansible-kind` checks the source and `LAB_REVISION`, then writes a private JSON file for `ansible-playbook --extra-vars @file`. It accepts only `lab_heading` (up to 40 ASCII letters, digits, spaces or hyphens, starting with a letter or digit) and `lab_show_title` (boolean, default `true`). This keeps `"007"` a string and `false` a boolean. The workflow controls inventory, connection and credentials. Local validation of these values does not establish cluster execution.

## Reference architectures {#reference-architectures}

| Goal | How the flow fits together |
| --- | --- |
| Provision an EC2 instance with Nginx | Terraform or OpenTofu provisions the instance. The configuration workflow reads the exact instance ID from a trusted output, waits for Systems Manager (SSM), applies the Nginx playbook, then checks HTTP health. Keep provisioning and configuration separate; a stack dependency can order them but does not replace passing the target. |
| Install or maintain an agent | A playbook makes sure an approved monitoring agent is at the intended version, configured, and running. Run it after provisioning, on demand, or periodically to correct drift. Verify service health and make repeat runs safe. |
| Apply a hardening baseline | Check a scoped fleet against a versioned OS baseline, then apply approved changes to a small batch in the maintenance window. Use the workflow's review gate when required and verify the machine still meets its operational checks. |
| Start and stop lab instances | Use a schedule to run AWS CLI and Bash against approved instances. Follow the [Day-2 scripts guide]({{< relref "/docs/tutorials/day2-scripts" >}}). Use Ansible for OS configuration after startup, not as a requirement for start/stop. |

## Configure an instance after it starts {#ec2-eventbridge-ssm}

**EC2 `running` → EventBridge → integration → Kubernetes reconcile request → Argo workflow → Ansible over SSM → verification and result.**

1. **Filter and qualify.** [EventBridge receives the EC2 state change](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/monitoring-instance-state-changes.html). Filter for `running`; the integration looks up the instance and checks it against approved accounts, regions, enrollment tags and a known target mapping. Do not use the event payload to select a playbook, role, namespace or arbitrary host.
2. **Request reconciliation.** For an enrolled instance, publish a request for the mapped stack via its existing same-name `IaCStackReconcileRequest` in the stack namespace. Grant the integration only `get` and `patch` on that request slot. Deduplicate redeliveries, reuse the same sequence on retry and serialize updates. It does not approve or run the playbook. [Request-slot RBAC and sequence](https://github.com/iacstack/iac-stack-controller/blob/main/docs/reconciliation-triggers.md#permit-an-operator-to-request-a-check).
3. **Check readiness before applying.** `running` does not mean SSM is ready. The workflow verifies the target and enrollment again, waits within a bounded timeout until the managed instance is reachable, and uses a separate runner identity scoped to the intended target and session/artifact permissions. If checks fail, do not apply.
4. **Configure and verify.** If any configured approval passes, run the idempotent playbook for that exact instance and verify the service or baseline. Report success only after verification. A periodic reconciliation can catch later drift even when the instance never changes EC2 state.

The external integration translates the event into a request; IaC Stack does not subscribe to EventBridge natively. The workflow owns the playbook, permissions and approval. See the [local Ansible lab]({{< relref "/docs/labs" >}}) for a small end-to-end example of the workflow pattern.

**Next:** [Register your workflow and map its outputs]({{< relref "/docs/tutorials/create-workflow" >}}).

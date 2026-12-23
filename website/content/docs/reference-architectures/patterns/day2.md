---
title: Day 2 operations
description: Use existing playbooks, scripts or CLIs for governed scheduled checks and on-demand operations.
weight: 30
---

Not every infrastructure task is a Terraform change. A platform can expose a reusable operation for rotating configuration, starting or stopping instances, maintaining agents, or collecting a read-only report. The workflow can use Ansible, shell scripts or an existing CLI; it does not need a Terraform state.

[![Day 2 operations: a registered IaCStack receives a scheduled or on-demand request, executes a trusted workflow and reports the observed result.]({{< site-asset "media/reference-architectures/06-day2.en.svg" >}})]({{< site-asset "media/reference-architectures/06-day2.en.svg" >}})

## How the architecture works

1. The platform versions the routine, registers a WorkflowTemplate and alias, and declares an IaCStack describing the permitted operation and targets.
2. Choose a trigger with the lifecycle that matches the operation. Continuous stacks support periodic interval or cron reconciliation checks. With v0.5.0, an OnDemand stack waits for an explicit, individual `IaCStackRunRequest` (from the CLI or an external scheduler). OnDemand rejects continuous drift schedules.
3. The controller coordinates the attempt. The workflow resolves the target, validates scope and current state, applies any required policy or approval, obtains authorization and the attempt-bound claim where required, and runs the approved routine.
4. Verify the effect and report the outcome through the execution contract. For example, stopping an already stopped instance may yield `NoChanges`, while a successful verified stop reports `Verified`. For an individual request, inspect its phase and reason. A verified stop can yield request phase `Succeeded` and reason `Verified` while the stack returns to `Idle`. This records the stop of that instance.

For individual requests, the registered integration must enable authorization. Bind the claim to the observed Argo Workflow UID before changing the target.

## Example repository boundaries

| Repository | Owner and contents |
| --- | --- |
| `operations-workflows` | Platform or operations team: versioned routines, runners and verification steps. |
| `platform-config` | Platform: workflow aliases, identities and approved target mappings. |
| `payments-operations` | Squad: approved operation stacks, base inputs and value constraints; per-environment declarations and reviewed schedule changes. |

Version the durable declaration in Git. Submit individual, short-lived requests through the Kubernetes API; don't edit the stack spec to perform a one-off action.

## Trade-offs

- **Continuous** suits recurring desired-state checks and drift correction. A cron schedule is a reconciliation trigger, not a separate script scheduler.
- **OnDemand** suits independent operations and parameters; it waits in Idle until requested, does not run due to editing its declaration, and does not monitor drift continuously.
- Both require workflow-defined target validation, restricted identity and safe retries. Ansible can manage OS configuration; a cloud CLI may be a more natural choice for start/stop.

## Go deeper

[Shell / CLI routines]({{< relref "/docs/tutorials/day2-scripts" >}}) · [Ansible]({{< relref "/docs/tutorials/ansible" >}}) · [OnDemand example]({{< relref "/docs/tutorials/ondemand-day2" >}}) · [Reconciliation triggers]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [Individual run-request API]({{< relref "/docs/reference/run-requests" >}})

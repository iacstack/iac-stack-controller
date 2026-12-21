---
title: Usage patterns
description: Reference architectures for provisioning, Day-2 operations, and integration.
weight: 4
---

Wondering whether IaC Stack fits a problem your team has? Start with these patterns. Each one shows how to split responsibilities between IaC Stack, your workflow, and your integrations without turning every example into a tutorial.

Want a hands-on starting point? Go to [Labs]({{< relref "/docs/labs" >}}). Want to adapt a workflow? Use the [Guides]({{< relref "/docs/tutorials" >}}).

**[Compare multi-account architectures]({{< relref "/docs/tutorials/multi-account-execution" >}}).** Choose between a central execution cluster and one per account.

## Plan a change across environments {#plan-fleet}

Before promoting a module revision, see what would change in each environment without applying it.

**Flow:** An external job selects authorized stacks → plan workflows → a report per environment.

There is no native plan-only mode in the controller. Register a dedicated workflow alias that runs plan and publishes a report, never apply. Your automation selects the stacks and aggregates the reports. Pin the code revision and use the intended backend for each target. A plan report is not a successful apply or evidence of `NoChanges` when the plan found changes.

## Configure an EC2 instance when ready {#external-event}

Install an agent when an enrolled EC2 instance comes up, without a manual handoff.

**Flow:** EventBridge sees `running` → integration checks scope and requests reconciliation → Argo runs Ansible over SSM → verifies the service.

IaC Stack receives the request, not the event. The bridge handles duplicates; the workflow waits for SSM and preserves any approval gate. [See the EC2, EventBridge, and Ansible design]({{< relref "/docs/tutorials/ansible#ec2-eventbridge-ssm" >}}).

## Hand off provisioning to configuration {#provisioning-handoff}

Deliver a working service, not just a running VM.

**Flow:** Terraform or OpenTofu provisions EC2 → Ansible installs Nginx → HTTP health check.

Use separate stacks and a dependency for ordering. It does not pass the EC2 ID or guarantee SSM readiness; handle both in the workflows.

## Stop test environments after hours {#finops}

Reduce idle hours without relying on someone to remember to stop instances.

**Flow:** Schedule → AWS CLI/Bash workflow → starts or stops authorized instances → records the result.

IaC Stack owns the schedule. Your workflow validates account, region and targets, respects exemptions and windows, and checks final state. [See the scripts guide]({{< relref "/docs/tutorials/day2-scripts" >}}).

## Detect drift without changing it blindly {#drift-review}

See what changed outside the pipeline before deciding whether to revert it.

**Flow:** Periodic check → workflow detects and records the difference → operator reviews → apply only when authorized.

The controller schedules the check and records the outcome; the workflow decides whether to report only or allow remediation. A schedule is not authorization. [See approval modes]({{< relref "/docs/operations/approval" >}}).

## Roll out agents and hardening in waves {#agent-rollout}

Update an agent or OS baseline without changing the whole fleet at once.

**Flow:** Approved inventory → Ansible configures a pilot group → health check → next wave, if approved.

Report outcomes through IaC Stack; your workflow owns batches, health checks, and stopping after the first failing batch. Do not advance on the playbook exit code alone.

## Offer self-service without handing out cloud access {#portal}

Let teams request infrastructure from a catalog without direct access to runner credentials.

**Flow:** Backstage or a form → opens a PR with the `IaCStack` → GitOps delivers intent → workflow enforces the rules → stack status.

The portal is your integration. Restrict what each team can request and keep PR approval separate from apply approval. [See Git delivery]({{< relref "/docs/tutorials/sync-from-git" >}}).

## Deliver connection details to the application {#gitops-bridge}

Avoid manually copying endpoints, regions, and resource names after an apply.

**Flow:** Workflow verifies infrastructure → publishes non-sensitive metadata to Parameter Store → External Secrets Operator (ESO), for example, syncs that metadata to the application.

IaC Stack records the outcome; your workflow and integrations handle publishing and syncing. Keep metadata separate from credentials and scope publishers and readers.

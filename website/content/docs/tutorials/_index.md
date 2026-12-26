---
title: Integration and customization guides
linkTitle: Guides
description: Integrate Git, adapt workflows, and bring your own runner.
weight: 30
aliases: ["/guides/", "/docs/tutorials/consumer-examples/", "/docs/tutorials/checkov-security-review/", "/docs/tutorials/infracost-review/"]
---

Start here when you have run a stack and want to adapt it to your tools or team. If you haven't run one yet, use the [manual approval quickstart]({{< relref "/docs/getting-started" >}}) first. The guides use a compatible Kubernetes cluster with the required workflows, identities and access; a disposable example environment is optional.

**After verifying your first 0.8 manual stack**

- [Detect drift and decide whether to correct it]({{< relref "/docs/tutorials/manual-drift" >}}).
- [Submit an individual RunRequest and inspect the result]({{< relref "/docs/tutorials/manual-run-request" >}}).

**[Explore usage patterns]({{< relref "/docs/tutorials/usage-patterns" >}}).** Find an architecture worth trying before choosing a step-by-step guide.

**Start with [Create and register your own workflow]({{< relref "/docs/tutorials/create-workflow" >}}).**

[Configure RBAC and workload identity]({{< relref "/docs/operations/rbac-identity" >}}) for your workflows.

[Evaluate adoption]({{< relref "/docs/tutorials/evaluating-adoption" >}}): operational cost, cluster scope, recovery, and credentials.

## Bring Terraform or OpenTofu

- [Bring your existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}): keep your modules, backend, and scripts; adapt the steps to the registered Argo template.
- [Migrate from GitHub Actions]({{< relref "/docs/tutorials/migrate-github-actions" >}}) or [build a multi-step pipeline]({{< relref "/docs/tutorials/build-pipeline" >}}) and [pass the plan between pods]({{< relref "/docs/tutorials/workspace-artifacts" >}}).

## Bring Ansible

Follow [Run an Ansible playbook]({{< relref "/docs/tutorials/ansible" >}}) and use the [custom runner guide]({{< relref "/docs/tutorials/custom-runner" >}}) to bring your tools and follow the [execution contract]({{< relref "/docs/reference/execution-contract" >}}). A registered workflow can run your playbook. An end-to-end Ansible recipe for this release and EC2 configuration via SSM are planned, not covered by this guide.

## Bring shell scripts or a CLI

Follow [Run Day-2 scripts and CLIs]({{< relref "/docs/tutorials/day2-scripts" >}}). [Build a custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) and use the [execution CLI reference]({{< relref "/docs/reference/execution-cli" >}}) to return results. Bring the tools and permissions the job needs; the official Terraform and OpenTofu runners do not include the AWS CLI. An AWS CLI/Bash Day-2 recipe is planned.

- [Schedule or request reconciliation]({{< relref "/docs/tutorials/reconciliation-triggers" >}}): configure periodic checks or request execution using the Kubernetes API.
- [Run Day 2 on demand]({{< relref "/docs/tutorials/ondemand-day2" >}}): register once, request install/verify, and inspect the local result (v0.5.0).

- [Inspect scheduled drift]({{< relref "/docs/tutorials/drift-inspection" >}}): diagnostic exercise and v0.6.0 limits.
- [Inspect an event-driven RunRequest]({{< relref "/docs/tutorials/event-run-inspection" >}}): individual request and workflow tracking.

## Connect GitOps and governance

- [Sync a stack from Git using Argo CD]({{< relref "/docs/tutorials/sync-from-git" >}}). Sync delivers the declaration; it does not replace approval in a workflow that requires it.
- [Understand approval modes]({{< relref "/docs/operations/approval" >}}) or [customize the Argo review experience]({{< relref "/docs/argo-customization" >}}).
- [Set up managed approval in the terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md#try-it) when the workflow is explicitly configured for it.

- [Add IaC Policy Gate]({{< relref "/docs/tutorials/policy-gate" >}}): learn Plan → Gate → apply, review or deny; [harden your workflow]({{< relref "/docs/tutorials/secure-workflows" >}}) separately.

## Observe the fleet

[Import the Grafana dashboard]({{< relref "/docs/tutorials/fleet-dashboard" >}}) to monitor health, waits, drift and policy diagnostics with your platform collector.

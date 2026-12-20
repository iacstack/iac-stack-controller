---
title: Operations
weight: 40
---

Use this section to inspect an execution, diagnose a failure, or connect the controller's telemetry to your platform.

- [Single-stack diagnostics]({{< relref "/docs/operations/troubleshooting#stack-status" >}}) uses `kubectl iacstack status` without Argo read access.
- [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}) follows one stack from its spec and status to the Workflow, Pods, and logs.
- [Argo Workflows UI]({{< relref "/docs/operations/argo-ui" >}}) covers access, the execution graph, and what the pipeline publishes for review.
- [Observability]({{< relref "/docs/operations/observability" >}}) covers metrics, logs, events, and how to collect them.
- [Helm upgrades and uninstall]({{< relref "/docs/operations/helm-lifecycle" >}}) covers the controller release and CRD lifecycle.
- [Release security]({{< relref "/docs/operations/release-security" >}}) explains the image scans, release gates and upstream exceptions.
- [Kind test suite]({{< relref "/docs/operations/kind-test-suite" >}}) provides a disposable environment with example workflows.

- [Managed approval from the terminal](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) explains the opt-in workflow mode, artifacts, and permissions.

{{< alpha-guide "operations/terminal-approval" >}}

## Lifecycle and state

Use suspension to pause new reconciliation. `Retain` preserves resources when deleting a stack. `Destroy` requests a workflow teardown. Back up state, verify the selected target, and review any destroy plan before approval. If another automation owns that backend, complete the handoff before enabling writes.

During controller or template upgrades, drain active attempts before changing aliases, templates, ServiceAccounts or protocol configuration. Preserve the CRD and CRs during deployment rollback. For authorization-free workflows, observe the existing attempt through termination before recovering a missing execution.

[Architecture]({{< relref "/docs/architecture" >}}) · [IaCStack API]({{< relref "/docs/reference/iacstack-api" >}})

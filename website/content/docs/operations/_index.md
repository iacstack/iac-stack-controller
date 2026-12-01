---
title: Operations
weight: 45
---

## Inspect a stack

```bash
kubectl -n platform-system get iacstack
kubectl -n platform-system describe iacstack STACK
kubectl -n platform-system get iacstack STACK -o json | jq '.status'
kubectl -n platform-system logs deployment/iacstack-controller --tail=100
```

Use the workflow identifier in the stack status to inspect the matching Workflow in Argo. Keep the stack condition, workflow nodes and logs together when diagnosing an attempt.

| Signal | What to inspect |
| --- | --- |
| Waiting for approval | Find the suspend node and the plan associated with that workflow. |
| `Blocked` | Inspect the workflow result and its policy or approval reason. |
| No visible workflow | Check the alias, template namespace and controller RBAC. For an execution reported lost, investigate Pods, backend and state lock before attempting recovery. |
| Drift | Inspect the trigger, the workflow's plan and its policy. Check that the target converges after auto-apply or approval. |

## Lifecycle and state

Use suspension to pause new reconciliation. `Retain` preserves resources when deleting a stack. `Destroy` requests a workflow teardown. Back up state, verify the selected target, and review any destroy plan before approval. If another automation owns that backend, complete the handoff before enabling writes.

During controller or template upgrades, drain active attempts before changing aliases, templates, ServiceAccounts or protocol configuration. Preserve the CRD and CRs during deployment rollback. For authorization-free workflows, observe the existing attempt through termination before recovering a missing execution.

[Architecture]({{< relref "/docs/architecture" >}}) · [IaCStack API]({{< relref "/docs/reference/iacstack-api" >}})

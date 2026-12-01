---
title: Bring your own workflow
weight: 60
---

You can reuse the modules, backend, runner and governance from an existing pipeline, including one currently running on GitHub Actions. Adapt the execution logic into an Argo WorkflowTemplate and connect it through the IaCStack execution contract.

1. Identify where the old pipeline resolves source and target, plans, reviews and applies.
2. Package the runner dependencies and the versioned `iacstack` CLI. Alternatively, implement the transport defined in the execution contract.
3. Give the workflow a ServiceAccount for its target and state. Register its alias, template and contract settings in the controller. Select it with `spec.workflowRef.name`.
4. Check target identity, backend binding, locking and state ownership. Disable writes from the old pipeline during the handoff.
5. Run the first plan in a controlled environment. An adoption with identical configuration should report `NoChanges` and preserve resource identities. Exercise a controlled input change before regular use.

![Existing pipeline before and after adoption]({{< site-asset "diagrams/seamless-adoption.svg" >}})

[Execution contract and CLI]({{< relref "/docs/reference/execution-contract" >}}) · [Operations]({{< relref "/docs/operations" >}})

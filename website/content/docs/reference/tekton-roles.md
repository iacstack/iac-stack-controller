---
title: Tekton task roles
description: Bind a plan, a human decision and a verified result to one PipelineRun.
weight: 21
---

**Experimental v0.7 candidate. Qualification pending.** Argo remains the default. Install Tekton Pipelines separately and enable the [authorized profile]({{< relref "/docs/getting-started/helm#rbac-and-namespaces" >}}). The platform team owns the Pipeline, credentials and permissions. Stack authors select an authorized definition.

## Choose who publishes each result

Suppose a plan feeds security and cost checks in parallel. A policy task waits for both and publishes the decision. Mark this task `v1.plan`. A review task may then wait for a human. A third task can check the target before a final task claims, applies and verifies the change. Only the final task produces the contractual write result. The controller does not inspect the security report or enforce the graph.

| Literal marker | Producer | Evidence |
| --- | --- | --- |
| `v1.plan` | One inline TaskSpec | A successful TaskRun with string Results `signal`, `decision` and `plan-id`. |
| `v1.approval` | At most one `IaCStackApprovalGate` custom task | A bound CustomRun with the exact plan ID when the signal requires approval. |
| `v1.apply` | One inline TaskSpec for a workflow that can write | A TaskRun that verifies the effect and publishes `result`. This includes destroy. |
| None | Auxiliary tasks | Their output can feed the policy task. It cannot replace a contractual Result. |

Place the marker in `spec.tasks[].params`. Declare the parameter on the inline task too. These fragments show the plan producer's fields. Add the actual trusted steps in your Pipeline.

```yaml
params:
  - {name: iacstack-contract-role, value: v1.plan}
  - {name: intent, value: "$(params.intent)"}
  - {name: uid, value: "$(context.pipelineRun.uid)"}
```

```yaml
taskSpec:
  params:
    - {name: iacstack-contract-role, type: string}
    - {name: intent, type: string}
    - {name: uid, type: string}
  results:
    - {name: signal, type: string}
    - {name: decision, type: string}
    - {name: plan-id, type: string}
```

Keep plan and apply steps inline. Reserve `iacstack-contract-role` for task parameters. Declaring a gate also requires an apply producer. Give the gate only the marker and plan ID. Use a positive timeout if configured.

The string `intent` carries one [JSON envelope]({{< relref "/docs/reference/execution-contract" >}}). For apply, forward the same intent and UID plus the exact `plan-id`. For approval, pass its marker and `plan-id` to the known `iacstack.io/v1alpha1` custom task. The engine creates a `tekton.dev/v1beta1` CustomRun. This wait needs no runner pod. A storage helper may remain.

## Follow the signal

- **Allow.** Direct and policy-approved changes can skip human review. Require the bound plan and the active apply TaskRun before a technical grant. The runner must wait for and claim authorization before writing.
- **RequireApproval.** Require the exact accepted `IaCStackApproval` delivered to the legitimate gate before apply. Skipping the task, resuming a branch or seeing a successful condition cannot replace that decision. Rejection, expiry or cancellation blocks the change.
- **Deny or NoChanges.** Neither runs a gate or writes infrastructure. A plan-only definition can omit the apply task for these outcomes. NoChanges cannot verify destroy. This profile does not replace a separate read-only CheckRequest.
- **Missing or contradictory result.** Inspect the producer, native UIDs and status. Never infer Allow from a skipped task. Do not retry a possible write to recover a failed notification.

Read the sanitized preview with permission to get the **specific immutable review Secret**. Verify its UID, digest and plan identity. Protect the private saved plan separately, including on Allow. Use [steps, history and logs]({{< relref "/docs/reference/operator-cli#history" >}}) to inspect retained evidence. A CustomRun has no pod log.

## Publish safely

Only trusted maintainers may publish definitions or launch workloads with the runner account. Enforce names, immutable images, references and allowed inputs at admission. A parent spec digest covers an external reference only. Require verifiable immutable auxiliary dependencies or keep them inline. The role marker is public data. A claim identifies the attempt and PipelineRun, not which TaskRun called the API.

Use matrix, idempotent retries and final notifications only for auxiliary work where the cluster supports them. Do not put producers in matrix or `finally`, suppress their errors, enable task or step retries on them or let helpers mutate infrastructure. Protect all scripts, sidecars and hooks. Keep the configured account and use only the available `work` workspace binding.

Unmarked Pipelines retain the literal v0.6 profile. Any reserved marker selects explicit validation. Duplicate roles or names, a dynamic marker or an absent plan producer block that profile. Upgrade the controller and readers first. Drain and restore compatible literal definitions before [rollback]({{< relref "/docs/operations/helm-lifecycle#legacy-inputs" >}}).

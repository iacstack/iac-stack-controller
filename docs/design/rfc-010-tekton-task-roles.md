# RFC 010 — Tekton task roles independent of Pipeline topology

**Accepted design for v0.7. Experimental, opt-in, pending qualification.** Extends [RFC 007](rfc-007-tekton-engine.md) and [ADR 0021](../adr/0021-tekton-contract-roles.md). Argo remains the default and keeps its output mappings and managed Suspend contract. The seven CRDs, public intent and isolated CheckRequest protocol are unchanged.

## What the platform controls

The author chooses the Pipeline's graph, conditions, dependencies, containers and steps. The controller recognizes evidence inside that graph. It does not evaluate arbitrary policy, infer safety from `runAfter` or replicate Tekton scheduling. A skipped predecessor can still release another task. Branches, parallel scanners and alternative prerequisites must converge on one authoritative decision if their results matter.

For example, a platform can save a plan, run security and cost checks in parallel, then consolidate those checks in the policy task. That final task produces the plan signal. A conditional CustomRun handles human review. An intermediate task can validate the target again. The apply task can have several steps, including independent verification before reporting success. Notifications may follow. A later task cannot replace the producer's result.

## Select a profile

A definition without a role marker retains the literal v0.6 contract. The first reserved `iacstack-contract-role` parameter opts the definition into the explicit profile. Validate the entire profile even if one task happens to use a legacy name. Reject dynamic, duplicate, partial or unknown markers. Reject duplicate task names across `tasks` and `finally`. Never fall back from a broken marked definition. Inventory collisions before rollout.

Place each literal marker in `spec.tasks[].params`. Reserve the name for these declarations, never a top-level Pipeline parameter. An approval role requires an apply role and the exact gate parameters (marker and plan ID). An optional gate timeout must be positive. Do not add an unmarked IaCStackApprovalGate. Use inline steps for plan and apply. Declare a matching string parameter in each inline TaskSpec. Preserve the existing string `intent` containing the full JSON request, the PipelineRun `uid` and the `plan-id` where required. The marker belongs to the trusted definition. Neither an input nor a runtime override can select a role.

| Marker | Declaration | Evidence |
| --- | --- | --- |
| `v1.plan` | Exactly one inline TaskSpec | One successful TaskRun consolidates the string Results `signal`, `decision` and `plan-id`. It may consume a plan prepared by another task. |
| `v1.approval` | At most one known `iacstack.io/v1alpha1` custom task of kind `IaCStackApprovalGate` | One legitimate `tekton.dev/v1beta1` CustomRun with the exact plan ID when required. The same manager delivers the single IaCStackApproval. No approval runner pod is needed. |
| `v1.apply` | At most one inline TaskSpec, required for any write including destroy | A bound TaskRun consumes intent, UID and plan ID, waits for technical authorization, claims, verifies the saved plan and writes. It emits the string Result `result` after checking the effect. |
| Unmarked | Any number of platform-approved auxiliaries | Native evidence for diagnostics only. A same-name Result, display name or position cannot replace a role. |

This is a declaration fragment. Supply steps, images, TaskSpec parameter and result declarations and dependencies in the trusted Pipeline. See the [marked plan-only example](../../examples/typed-inputs/tekton.yaml) and [literal reference](../../examples/tekton/pipeline.yaml).

```yaml
tasks:
  - name: policy-verdict
    params:
      - {name: iacstack-contract-role, value: v1.plan}
      - {name: intent, value: "$(params.intent)"}
      - {name: uid, value: "$(context.pipelineRun.uid)"}
  - name: human-review
    when:
      - input: "$(tasks.policy-verdict.results.decision)"
        operator: in
        values: [RequireApproval]
    taskRef: {apiVersion: iacstack.io/v1alpha1, kind: IaCStackApprovalGate}
    params:
      - {name: iacstack-contract-role, value: v1.approval}
      - {name: plan-id, value: "$(tasks.policy-verdict.results.plan-id)"}
  - name: execute
    runAfter: [human-review]
    when:
      - input: "$(tasks.policy-verdict.results.decision)"
        operator: in
        values: [Allow, RequireApproval]
    params:
      - {name: iacstack-contract-role, value: v1.apply}
      - {name: intent, value: "$(params.intent)"}
      - {name: uid, value: "$(context.pipelineRun.uid)"}
      - {name: plan-id, value: "$(tasks.policy-verdict.results.plan-id)"}
```

## Bind evidence before delivery or grant

1. Verify the admitted spec, ServiceAccount, required params, result names and types, stack and execution scope. For a static alias check the authorized digest. For native selection compare the live definition and account with the current cache and frozen identities. Recheck before creation and submit the approved spec inline. A removed or replaced definition cannot redirect an existing run.
2. Reconstruct the same map of task names to roles from the verified inline PipelineRun spec for creation, matching, observation, gate reconciliation, approval delivery, CLI and retained history. Verify the actual parent UID, namespace, GVK, spec digest and attempt. Restart cannot change a reviewed mapping.
3. Classify `childReferences` by `pipelineTaskName`. They do not establish a child UID. Read each real producer and verify GVK, name, namespace, controlling owner including parent UID, ServiceAccount where applicable, materialized marker, identity params and plan ID. Persist first observed role UIDs by compare-and-set before acting and compare them on every read. Never let two roles share a child. Persist only the bounded producer identities.
4. An expected child still propagating can leave observation pending without a grant. Ambiguous origin, a changed observed UID, a missing required producer at completion, an unknown extension or contradictory evidence cannot authorize. Check auxiliaries independently for authorized inspection. Never update an unrelated, auxiliary or orphan CustomRun. Never search the entire matrix for an alternative signal.
5. Require success of the bound plan producer, strict single-valued Results and consistent decision, resolution, UID and hashes. For a mutable plan retain the immutable review Secret UID and digest even on Allow. Authorized readers verify the sanitized bytes separately from the private saved plan. The runner rechecks the actual saved plan, target and backend before writing.
6. On RequireApproval validate the decision against the exact stack, attempt, plan, review and gate UID. Enforce the effective expiry including the parent and gate timeouts. Deliver once with concurrency checks. Respect cancellation. A successful CustomRun condition alone is insufficient. Once approval was required, a later Allow cannot downgrade it.
7. For a marked mutation, first observe the matching apply TaskRun in progress with correct plan and identity. Its runner waits for the handshake before mutation. Do not require a grant to create that TaskRun or wait for terminal PipelineRun status before granting. An apply observed before a required decision is invalid once ordering is confirmed. Recheck evidence and [grant and claim conditions](rfc-009-execution-identity-and-native-inputs.md#decisions) before each effect.
8. After an effective claim, wait for a compatible terminal parent and a matching verified functional result from the authorized apply child. A failed notification may leave final proof incomplete. Inspect the actual state before recovery. Never replay an apply to repair an auxiliary task.

## Decision table

| Signal | Required path |
| --- | --- |
| Allow | A bound mutable plan, no executed gate, no outstanding approval requirement, active apply and technical authorization. A trusted direct profile or a governed policy can choose this path. |
| RequireApproval | A delivered positive decision from the expected gate, then active apply and technical authorization. A missing, skipped, rejected, expired, replaced or cancelled gate blocks the start. |
| Deny | No gate or apply execution and no grant. Parent success cannot override denial. |
| NoChanges | Compatible apply operation with coherent final evidence and no executed gate, apply or claim. Never accept this as destroy verification. |
| Missing or invalid | Wait only while genuine evidence may still arrive. A terminal parent without functional evidence cannot establish Verified. |

A plan-only definition can emit Deny or compatible NoChanges without a dummy apply task. It cannot perform a mutable operation or stand in for the [isolated checker](rfc-008-dependency-impact.md).

## Publication and native limits

- Contract roles are singular. Reject matrix, native task or step retries, observed prior attempts, suppressed producer failures and roles in `finally`. A controller-authorized retry receives a new attempt identity.
- Auxiliary tasks may run before, between, beside or after producers. Matrix requires a compatible cluster. Permit only idempotent auxiliary retries. Keep final tasks limited to safe diagnostics and notifications. Never put mutating IaC, gate evidence or premature plan or state removal there.
- External TaskRefs and resolvers for auxiliaries need immutable publication and admission controls. The parent's digest covers the reference, not the resolved implementation. If immutability cannot be verified use inline definitions or reject them. No extra engine resolver permissions are implied. Protect images, dependencies, hooks, sidecars, workspaces and credentials. Only the configured account and optional `work` workspace are provided by this adapter. A missing required binding blocks execution.
- A common runner identity cannot attest the calling TaskRun UID. A marker is a declaration, not a credential. Restrict workload and claim creation to trusted actors. The platform must prevent parallel writers and privileged helper code from bypassing the protocol. This design cannot prove a trusted executor tells the truth. A mandatory human-review policy must be enforced at publication and reflected by RequireApproval.
- Keep status and `failedStep` within the public vocabulary. Do not infer an apply failure from an auxiliary failure. For logs use the verified task and Pod, choosing an unambiguous node and observed container. History requires compatible binding, retained objects and read access.

## Qualification and rollback

Target the pinned Tekton Pipelines version in the [Kind harness](../../tests/e2e/parity/kind.sh). Exercise real child parameter materialization, parallel auxiliaries, branch skips, an idempotent retry, matrix where available, multiple steps, direct and governed paths, denial, expiry, cancellation, identity swaps, stale approval, restart and terminal failure after claim. Observe both effect and absence of effect, including backend state, claim, review digest and UIDs. Record unsupported cluster features separately. A workspace helper may exist during a pod-free approval wait.

Upgrade readers and controller before publishing marked definitions. To roll back, freeze submissions, drain attempts, retain identity and review evidence, restore verified literal definitions and compatible bindings, then follow [RFC 009](rfc-009-execution-identity-and-native-inputs.md#upgrade-and-reversibility). Do not reinterpret active or retained runs under another profile. Extra producer roles, automatic negotiation and task-specific caller attestation are outside this design.

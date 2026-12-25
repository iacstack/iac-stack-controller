---
title: Inspect a scheduled drift run
description: Observe drift scheduling and the approval boundary in an existing sandbox.
weight: 63
---

This is a diagnostic exercise for an existing **disposable, verified Continuous stack**, not the qualified Manual-first lab. The v0.6.0 EKS field test detected an out-of-band tag, paused at the native Argo gate and ran another GitOps execution when the schedule changed. The streamlined managed approval and scheduler-only change behavior remain pending qualification.

## 1. Read the baseline

Use the authorized context and namespace. Start with a verified stack with no active attempt. Choose the stack explicitly. Install the matching [operator CLI]({{< relref "/docs/reference/operator-cli" >}}) if available; otherwise inspect the resource using kubectl.

```bash
kubectl config current-context
NS=platform-system
read -r -p 'Disposable stack name: ' STACK
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq '{generation: .metadata.generation, reconciliation: .spec.reconciliation,
       capabilities: .status.capabilities, execution: .status.execution}'
kubectl iacstack status "$STACK" -n "$NS"
```

A `DriftCheck` trigger indicates why the execution was scheduled. It does not guarantee a read-only pipeline. When `capabilities.check` is false, a normal reconciliation workflow can run and may require approval or mutate infrastructure according to its contract. Verify the alias and its actual approval mode before proceeding.

## 2. Observe a scheduled execution

Use an existing schedule or, only in a disposable stack whose owners authorize this test, set a short interval in the source declaration (for example `driftCheckInterval: 2m`). Preserve other reconciliation fields. Do not combine interval and cron. For GitOps-managed stacks make this change through Git. In v0.6.0 a schedule edit can start a new GitOps run or cancel a waiting execution. Wait for any such initial run to reach a known terminal state before measuring the periodic trigger.

For a real EKS test, verify the AWS identity, region, VPC and exact security group owned by this stack. Use only a lab-only tag not required by policy or another owner; save its original value. In Kind, use the [existing local ConfigMap drift exercise]({{< relref "/docs/kind-labs" >}}#3-change-a-configmap-outside-the-workflow) rather than AWS. Do not change ingress or egress rules for this exercise. After the external edit do not change the stack spec; wait for the next scheduled run.

```bash
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
```

When a new execution appears, check for `DriftCheck`, its sequence, Workflow reference and phase. Use the exact plan step shown by `steps` (for the EKS manual workflow, `Terraform-Plan`):

```bash
kubectl iacstack logs "$STACK" -n "$NS" --step Terraform-Plan
```

Inspect the plan for the expected tag difference only. Stop if it contains other changes. A no-change plan may finish without a gate. For a compatible managed gate, follow the [approval documentation]({{< relref "/docs/operations/approval" >}}); the native Argo gate uses a separate procedure. Detection is not authorization to correct drift. Never approve a plan that was not reviewed.

## 3. Verify and restore

Record the trigger, sequence, attempt, workflow UID, plan result, approval mode and resource state before and after. A rejection should not mutate the target. If the run is terminal and the experiment is complete, restore any lab-only tag and the original schedule via the same authorized ownership path. A schedule restoration can trigger another run in v0.6.0; inspect the outcome rather than assuming the controller is idle. Do not delete shared state, locks or artifacts.

The target of future qualification is to change the schedule without starting a GitOps Apply, and to correct real drift via managed approval. The current exercise does not establish either behavior. [Schedule configuration]({{< relref "/docs/tutorials/reconciliation-triggers" >}}) · [EKS cleanup]({{< relref "/docs/eks-labs/cleanup" >}}).

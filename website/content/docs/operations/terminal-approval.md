---
title: Review and approve from the terminal
description: Find the active run, read the saved review artifact, and submit a Kubernetes approval.
weight: 7
draft: true
---

**Development preview.** Install the controller, runner, and CRDs from the same revision as described in the [composable lab]({{< relref "/docs/labs/composable" >}}). Native Argo approval is the default. To enable approval from the terminal, edit `manual/workflow.yaml`:

1. In `spec.arguments.parameters`, set `approval-mode` to `managed`. Adjust `approval-ttl` for a shorter lab window if needed.
2. In `plan.container.env`, set `PUBLISH_REVIEW` to `"true"`. Add `{name: plan-review-text, path: /tmp/plan.txt, archive: {none: {}}}` under `plan.outputs.artifacts`.
3. To require a ticket, set `require-chg` to `"true"` and add `chg` to the `approval` inputs and outputs following the [contract example in GitHub](https://github.com/iacstack/iac-stack-controller/blob/742b47fdb6d914fa2630e3092144d3b10f3e592d/docs/managed-approval.md#try-it). Omit it otherwise.
4. Configure a private Argo artifact repository, retain the evidence past the approval deadline, and reapply the lab with `kubectl apply -k examples/composable-pipeline`. The S3 state backend is independent of that repository.

## 1. Find the pending run

Read the gate from one stack snapshot. The Workflow UID, node ID, plan ID and deadline identify the exact decision. A generic `Waiting` status does not necessarily mean a human approval is pending. For step logs, see [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

First list stacks in the namespace. Then save one response for the selected stack: the extracted ID and artifact route will come from that same snapshot.

```bash
NS=platform-system
STACK=compose-manual
kubectl -n "$NS" get iacstacks
```

```bash
SNAPSHOT="$(kubectl -n "$NS" get iacstack "$STACK" -o json)"
```

Confirm that `pending` is true and check the expiry. Keep the ID and use it only after reading the evidence in step 2.

```bash
jq '.status.execution.approval | {pending, planID, expiresAt, required}' <<< "$SNAPSHOT"
REVIEWED_ID="$(jq -er '.status.execution.approval.planID' <<< "$SNAPSHOT")"
```

## 2. Read the evidence that belongs to that plan

Use the same snapshot to obtain the artifact route. Set `IACSTACK_ARGO_URL` to your trusted HTTPS Argo Server and `IACSTACK_ARGO_TOKEN` to a short-lived token for your Kubernetes reading identity. The Argo Server uses client authentication and its own storage access. You need no direct S3 credentials.

```bash
ARTIFACT_PATH="$(iacstack approval plan-path <<< "$SNAPSHOT")" &&
  printf 'Authorization: Bearer %s\n' "$IACSTACK_ARGO_TOKEN" |
    curl -fsS --proto '=https' -H @- "${IACSTACK_ARGO_URL%/}$ARTIFACT_PATH"
```

This reads the saved review file even after the Plan Pod is removed, as long as Argo can still find the workflow and artifact. It does not recover arbitrary logs. When using the optional plugin for a quick look, `kubectl iacstack plan "$STACK" -n "$NS"` fetches the current gate, so use the snapshot method above when binding evidence to a decision.

To inspect other workflow steps, use `kubectl iacstack steps "$STACK" -n "$NS"`, `kubectl iacstack logs "$STACK" -n "$NS" --step team-check`, or `kubectl iacstack artifacts "$STACK" -n "$NS" --step team-check`. Step and artifact names come from the workflow.

## 3. Decide and watch the result

Install the example plugin `kubectl-iacstack` and the same-revision `iacstack` binary on your PATH. Submit the ID printed from the snapshot you actually reviewed. Omit `--field` when the workflow does not require CHG.

```bash
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "$REVIEWED_ID" --field chg=CHG00042
kubectl -n "$NS" get iacstack "$STACK" -w
```

To reject instead of approving:

```bash
kubectl iacstack reject "$STACK" -n "$NS" --plan-id "$REVIEWED_ID"
```

Only identities allowed to create `iacstackapprovals.iacstack.io` in the stack namespace can submit a decision. Reviewers need separate read access to the stack and Workflow. Approvers do not need write access to Workflows. The controller validates the decision and delivers it to the matching gate; Argo executes Apply using the same saved plan. A rejection, expired decision, or replaced plan does not authorize Apply. A successful submission is not a successful Apply: watch the stack and check its final conditions.

Managed approval currently supports one designated gate per run and does not support compressed or offloaded node status. The workflow decides whether it needs a gate at all. A native Argo Resume does not replace an accepted decision for a managed gate. For workflow outputs, RBAC, and the full contract, see the [managed approval guide in GitHub](https://github.com/iacstack/iac-stack-controller/blob/742b47fdb6d914fa2630e3092144d3b10f3e592d/docs/managed-approval.md).

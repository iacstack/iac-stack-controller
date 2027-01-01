---
title: Manual approval commands
weight: 8
description: Review a plan and approve or reject it on Kubernetes.
---

Use these commands to review an existing stack. To set up your environment and create your first stack, choose a [Quickstart]({{< relref "/docs/getting-started" >}}) and follow it through cleanup.

The Quickstarts read review text through the Kubernetes API. Argo embeds it in the Workflow and Tekton uses an immutable Secret. Configure private HTTPS access for profiles using external Argo artifacts.

## Follow and review

With the [operator CLI]({{< relref "/docs/reference/operator-cli" >}}) installed, replace STACK and NAMESPACE with actual values:

```bash
kubectl get iacstack STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

The table shows `NAME  STATUS  APPROVAL  DRIFT  NEXT ACTION  AGE`.

Use the exact plan step name. Confirm that the resource has not been created while the gate waits. For managed approval, retrieve the plan with `kubectl iacstack plan STACK -n NAMESPACE` and use its exact ID when approving or rejecting. Do not use these commands for legacy gates; follow the corresponding recipe.

### Distinguish native and managed gates

In native mode the wait belongs to Argo; in managed mode the controller records a pending approval linked to the plan and execution. A stack in `Waiting` does not prove that CLI approval is available. Inspect:

```bash
kubectl -n NAMESPACE get iacstack STACK -o json |
  jq '.status | {capabilities, approval: .execution.approval}'
```

For a compatible managed workflow with artifact access, use `kubectl iacstack plan STACK -n NAMESPACE` to inspect the pending plan. The decision requires the exact ID of the plan you reviewed, not an illustrative ID. Follow the [snapshot-bound review procedure](https://github.com/iacstack/iac-stack-controller/blob/main/docs/managed-approval.md) and check the template's required fields. After reviewing, replace the placeholders and submit **one** decision:

```bash
kubectl iacstack approve STACK -n NAMESPACE --plan-id "$REVIEWED_ID"
# Or reject instead of approving:
kubectl iacstack reject STACK -n NAMESPACE --plan-id "$REVIEWED_ID"
```

Include `--field KEY=VALUE` as required by the gate contract. If the execution or plan changes, restart review. These commands do not convert a native gate into managed approval. Do not patch internal Argo nodes to bypass authorization.

## Verify and clean up

After approval, wait for the result and verify the NGINX page or S3 bucket. After rejection, confirm no mutation occurred. Approval is distinct from technical apply authorization.

Use the [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS]({{< relref "/docs/eks-labs/s3" >}}#cleanup) recipe cleanup. Retain does not automatically delete AWS resources.

## Next steps

[Direct and OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/getting-started/quickstart" >}}#verified) · [RunRequest]({{< relref "/docs/reference/run-requests" >}}).

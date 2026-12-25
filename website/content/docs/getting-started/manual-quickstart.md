---
title: Manual approval quickstart
weight: 8
description: Learn the review and approval lifecycle on Kind or EKS.
---

Choose one guide and follow it through cleanup. Both previews use managed manual approval and await validation in a clean environment. Review the plain-text plan in your terminal and decide whether the workflow may proceed.

- **[Kind quickstart · no AWS]({{< relref "/docs/getting-started/quickstart" >}})** — create a ConfigMap with OpenTofu in a disposable local cluster. Use kubectl to review and decide.
- **[EKS quickstart · AWS]({{< relref "/docs/eks-labs" >}})** — create a security group with Terraform on an existing EKS cluster. Use a disposable AWS account, broad runner permissions, the plugin and HTTPS access to Argo Server. AWS charges apply.

The rest of this page explains how to identify the gate with the CLI. The plugin is optional on Kind.

## Follow and review

With the [operator CLI]({{< relref "/docs/reference/operator-cli" >}}) installed, replace STACK and NAMESPACE with actual values:

```bash
kubectl iacstack status STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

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

After approval, wait for the result and verify the target ConfigMap or security group. After rejection, confirm no mutation occurred. Approval is distinct from technical apply authorization.

Use the [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS]({{< relref "/docs/eks-labs" >}}#cleanup) recipe cleanup. Retain does not automatically delete AWS resources.

## Next steps

[Direct and OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/drift-inspection" >}}) · [RunRequest]({{< relref "/docs/tutorials/event-run-inspection" >}}).

---
title: Manual approval quickstart
weight: 8
description: Review a plan and approve or reject it on Kubernetes.
---

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Wait for qualification and publication of the v0.7.0 packages.

1. **[Existing Kubernetes]({{< relref "/docs/getting-started/quickstart-kubernetes" >}})** — Create a ServiceAccount with OpenTofu in a test cluster you already have.
2. **[Kind from scratch]({{< relref "/docs/getting-started/quickstart" >}})** — Create a disposable local cluster and the same ServiceAccount without an AWS account.
3. **[EKS sandbox]({{< relref "/docs/eks-labs" >}})** — Create a security group using Terraform and Pod Identity. Use a disposable AWS account. The scoped EC2 policy awaits EKS validation. Charges apply.

These labs use persistent volumes for state. The plugin reads the review text through Kubernetes. Keep sensitive inputs out of the lab.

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

After approval, wait for the result and verify the target ServiceAccount or security group. After rejection, confirm no mutation occurred. Approval is distinct from technical apply authorization.

Use the [existing cluster]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#cleanup), [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS]({{< relref "/docs/eks-labs" >}}#cleanup) recipe cleanup. Retain does not automatically delete AWS resources.

## Next steps

[Direct and OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/manual-drift" >}}) · [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}).

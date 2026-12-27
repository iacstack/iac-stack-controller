---
title: Manual approval quickstart
weight: 8
description: Review a plan and approve or reject it on Kubernetes.
---

Choose one guide and follow it through cleanup. Use [the plugin]({{< relref "/docs/getting-started/install-cli" >}}) to review the plan and approve or reject the change. Use the v0.8.0 plugin, chart and runner together.

| Environment | Argo Workflows | Experimental Tekton |
| --- | --- | --- |
| Kind · PVC | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kind" >}}) |
| Kubernetes · StorageClass | [Create ServiceAccount]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}) | [Create ServiceAccount]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) |
| EKS · S3 | [Create security group]({{< relref "/docs/eks-labs/s3" >}}) | [Create security group]({{< relref "/docs/getting-started/tekton-eks" >}}) |

Start with Kind to try the controller without AWS. On existing Kubernetes, choose an available StorageClass. Both guides use OpenTofu. On EKS, Terraform creates one security group without rules. S3 stores Terraform state and, for Argo, private artifacts. Use a sandbox account. AWS charges apply.

For Argo on EKS, confirm private HTTPS access to plan artifacts before creating the stack. For other profiles the plugin reads the review through the Kubernetes API.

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

Use the [existing cluster]({{< relref "/docs/getting-started/quickstart-kubernetes" >}}#cleanup), [Kind]({{< relref "/docs/getting-started/quickstart" >}}#cleanup) or [EKS]({{< relref "/docs/eks-labs/s3" >}}#cleanup) recipe cleanup. Retain does not automatically delete AWS resources.

## Next steps

[Direct and OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/manual-drift" >}}) · [RunRequest]({{< relref "/docs/tutorials/manual-run-request" >}}).

---
title: Manual approval quickstart
weight: 8
description: Learn the review and approval lifecycle on Kind or EKS.
---

This is the recommended learning path. Simplified managed-approval manifests for first provisioning still require qualification. The links below lead to existing procedures; this is not a newly qualified executable recipe.

## 1. Prepare the environment

- **Kind:** [local bootstrap]({{< relref "/docs/getting-started/quickstart" >}}), without AWS. The current bootstrap creates a ConfigMap through direct apply.
- **EKS:** [prepare the sandbox]({{< relref "/docs/eks-labs" >}}), including Pod Identity, S3 state and artifacts. Do not run the Direct exercise before Manual.
- **Existing cluster:** [install with Helm]({{< relref "/docs/getting-started/helm" >}}) and configure the workflow and [approval permissions]({{< relref "/docs/operations/approval" >}}).

## 2. Register the workflow and request infrastructure

Follow the [Kind]({{< relref "/docs/kind-labs" >}}#1-manual-approval) or [EKS]({{< relref "/docs/eks-labs/manual-approval" >}}) recipe. Check the alias, runner identity, version and namespace before submitting the stack.

## 3. Follow and review

With the [operator CLI]({{< relref "/docs/reference/operator-cli" >}}) installed, replace STACK and NAMESPACE with actual values:

```bash
kubectl iacstack status STACK -n NAMESPACE
kubectl iacstack steps STACK -n NAMESPACE
kubectl iacstack logs STACK -n NAMESPACE --step STEP
```

Use the exact plan step name. Confirm that the resource has not been created while the gate waits. For managed approval, retrieve the plan with `kubectl iacstack plan STACK -n NAMESPACE` and use its exact ID when approving or rejecting. Do not use these commands for legacy gates; follow the corresponding recipe.

## 4. Verify and clean up

After approval, wait for the result and verify the target ConfigMap or security group. After rejection, confirm no mutation occurred. Approval is distinct from technical apply authorization.

Use the [Kind]({{< relref "/docs/kind-labs" >}}) or [EKS]({{< relref "/docs/eks-labs/cleanup" >}}) recipe cleanup. Retain does not automatically delete AWS resources.

## Next steps

[Direct and OPA]({{< relref "/docs/labs" >}}) · [Drift]({{< relref "/docs/tutorials/drift-inspection" >}}) · [RunRequest]({{< relref "/docs/tutorials/event-run-inspection" >}}).

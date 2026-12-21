---
title: Evaluate adoption
description: Assess cluster scope, operational cost, recovery, and credentials before a pilot.
weight: 5
---

Start with one existing module and one isolated stack. Keep the current backend and confirm the first plan reports `NoChanges` before moving ownership. Avoid two writers to the same state. Follow the [adoption checklist]({{< relref "/docs/tutorials/bring-your-own" >}}) for the cutover.

## What do we have to operate?

Run IaC Stack Controller and Argo Workflows in Kubernetes. Reuse Argo if it already covers your execution namespaces. Budget separately for always-on controllers, short-lived runner Pods (CPU, memory and concurrency), and the backend and artifact storage you choose. Size a pilot around concurrent plans, image sizes and retention rather than a fixed node count. The workflow team owns the templates and runner image updates; the platform team owns cluster permissions and upgrades.

## Can one controller watch multiple clusters?

One installation watches namespaces through its local Kubernetes API; it does not watch remote Kubernetes clusters. Install it in each cluster whose `IaCStack` objects it must reconcile, or deliver declarations to a central execution cluster with GitOps. A runner can target resources elsewhere if configured and authorized; that is not multi-cluster watching. Namespace isolation is not state isolation: keep ownership, state keys and cloud credentials separate by target.

## What if the controller restarts during apply?

An existing Workflow and its Pods belong to Argo, not to the IaC Stack Controller process. When the controller returns, it reconciles the recorded attempt; restarting the controller alone does not start a second apply. Kind regression coverage includes active apply and waiting approval. If the Workflow or runner was lost, the target may have changed partially: check Argo, backend state and locking before requesting another run. Do not assume the restart rolled anything back. [Troubleshooting]({{< relref "/docs/operations/troubleshooting" >}}).

## Runner identity and credentials {#runner-credentials}

- Use a dedicated Kubernetes ServiceAccount per workflow or trust boundary; grant the runner only access to its target, backend state and locking, and required artifact storage.
- In EKS, use EKS Pod Identity or IRSA for the runner ServiceAccount rather than static AWS keys. Keep state and review-artifact access scoped separately. [EKS setup and prerequisites]({{< relref "/docs/eks-labs" >}}).
- For a secret that cannot be replaced by workload identity, use your existing secret manager or a namespace-scoped Kubernetes Secret referenced by the workflow. Keep credentials out of Git, stack inputs, status and logs. The controller does not provision a secret manager or cloud IAM roles.

**Next step:** [Adapt an existing workflow]({{< relref "/docs/tutorials/bring-your-own" >}}).

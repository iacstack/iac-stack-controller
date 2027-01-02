---
title: Add IaC Policy Gate to your workflow
linkTitle: IaC Policy Gate
description: One plan, one decision and three easy paths to follow.
keywords: ["OPA", "Open Policy Agent"]
weight: 35
---

> The downloadable lab has its own pinned toolchain. Keep it separate from the v0.9.2 quickstarts. For a new workflow, [start with the generator]({{< relref "/docs/getting-started/generate" >}}).

**IaC Policy Gate** is a CLI written in Go with embedded OPA that evaluates Terraform and OpenTofu plan JSON using versioned rules and profiles. It runs between plan and apply and returns Allow, RequireApproval or Deny; it does not apply infrastructure or replace approval. The [Policy Gate documentation](https://policygate.iacstack.io/) explains rules, profiles and commands.

Already using IaC Stack and Argo? Put Gate between **plan** and **apply**. In this example, creating an owned ConfigMap is allowed; updating it asks for review; removing the owner blocks the change.

{{< policy-gate-flow >}}

There are three objects: **WorkflowTemplate → alias → IaCStack**. The Controller coordinates the attempt, [IaC Policy Gate](https://policygate.iacstack.io/) evaluates the full plan, and the workflow follows its decision.

[Download the complete manifests and scripts]({{< site-asset "examples/policy-gate/source.zip" >}}) and extract the directory. Static Terraform and OpenTofu variants are included. The Bash commands below assume the example runner and permissions are ready. If you need those or a disposable cluster, open the [optional setup]({{< relref "/docs/tutorials/policy-gate-setup" >}}).

## 1. WorkflowTemplate: plan → Gate → decision

This is the part that selects the path. `apply-change` runs **authorize → apply → verify** with the saved plan. `review-change` opens that path only after an **explicit Approve**.

{{< policy-gate-flow-source >}}

No changes finishes with NoChanges. A Gate error or invalid decision fails before apply. Gate exit 0 alone does not mean Allow.

Read the complete YAML and install your chosen variant:

{{< policy-gate-file "workflow-terraform.yaml" >}}
{{< policy-gate-file "workflow-opentofu.yaml" >}}

```bash
set -euo pipefail
ENGINE=terraform # or opentofu
kubectl apply -f "workflow-$ENGINE.yaml"
```

The template's `runner-image` is the image prepared by your team. Make the image available to the execution cluster using your platform's registry or image distribution method. The [optional setup]({{< relref "/docs/tutorials/policy-gate-setup" >}}) explains the runner, permissions and the disposable example environment.

## 2. Alias: connect outputs to the Controller

Add the alias to the values your installation already uses and apply them through your usual Helm procedure. Preserve your existing aliases.

{{< policy-gate-alias-source >}}

Keys on the left identify contract roles; values on the right match YAML `globalName` values. `intent` is the input. These names do not rename JSON or API status fields. For OpenTofu, the complete file already includes `policy-example-opentofu`.


## 3. IaCStack: select the workflow

The stack selects the alias and supplies desired configuration:

{{< policy-gate-file "stack-terraform.yaml" "open" >}}

For OpenTofu, use [stack-opentofu.yaml]({{< site-asset "examples/policy-gate/stack-opentofu.yaml" >}}).

## See the three results

### Allow: create and verify

```bash
STACK=policy-example-$ENGINE
kubectl apply -f "stack-$ENGINE.yaml"
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.reason}'=Verified --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
kubectl -n infrastructure get configmap "$STACK" -o jsonpath='{.data.message}'
```

**Result:** Verified and `Hello from a governed ConfigMap`. The workflow evaluated the saved plan, obtained authorization and a claim, applied and verified the real resource.

### RequireApproval: wait for your decision

Change the message. The Bash helper waits for the new attempt and a suspended `review` node before returning its name:

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "$STACK" --type merge \
  -p '{"spec":{"inputs":{"message":"Configuration reviewed by the platform team"}}}' \
  -o jsonpath='{.metadata.generation}')
WORKFLOW=$(bash wait-for-review.sh "$STACK" "$GENERATION")
kubectl iacstack status "$STACK" -n platform-system
```

**Result:** Waiting / RequireApproval; the ConfigMap stays unchanged. In the [Argo UI]({{< relref "/docs/operations/argo-ui" >}}), select `review`, choose Approve or Reject, then resume. That guide's viewer is read-only; approval requires a laboratory identity already authorized to update the Workflow, without expanding the viewer's access.

Or use an **Argo CLI compatible** with the installed runtime, with your authorized kubeconfig identity:

```bash
DECISION=Approve # or Reject
argo -n argo-workflows node set "$WORKFLOW" \
  --node-field-selector displayName=review --output-parameter "approval=$DECISION"
argo -n argo-workflows resume "$WORKFLOW" --node-field-selector displayName=review
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.finishedAt}' --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
```

**Approve → Verified. Reject → Blocked, without apply.** Resuming without an explicit Approve also blocks. This example uses native Argo approval; managed approval is a separate profile.

### Deny: block and preserve the resource

```bash
GENERATION=$(kubectl -n platform-system patch iacstack "$STACK" --type merge \
  -p '{"spec":{"inputs":{"owner":""}}}' -o jsonpath='{.metadata.generation}')
kubectl -n platform-system wait "iacstack/$STACK" \
  --for="jsonpath={.status.execution.intent.generation}=$GENERATION" --timeout=300s
kubectl -n platform-system wait "iacstack/$STACK" \
  --for=jsonpath='{.status.execution.phase}'=Blocked --timeout=300s
kubectl iacstack status "$STACK" -n platform-system
```

**Result:** Deny / Blocked; no apply and the ConfigMap is unchanged. Restore `owner: platform-team` before a new valid change.

Follow any attempt with:

```bash
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step evaluate-policy
```

The policy log shows the decision and findings summary without printing the full plan.

{{< policy-gate-validation >}}

This is a learning example, not the reinforced RFC-001 profile or a production security baseline. When adapting it, continue with [Keeping your workflows secure]({{< relref "/docs/tutorials/secure-workflows" >}}). Images, namespaces, RBAC and teardown are in the [optional setup]({{< relref "/docs/tutorials/policy-gate-setup" >}}).

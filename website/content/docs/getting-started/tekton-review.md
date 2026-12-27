---
title: Tekton · approval and cleanup
description: Verify the review bound to the PipelineRun and destroy only the lab target.
weight: 19
---

Keep the Quickstart shell open. Repeat this procedure for every creation, repair or destruction plan.

[Kind / PVC]({{< relref "/docs/getting-started/tekton-kind" >}}) · [Kubernetes / StorageClass]({{< relref "/docs/getting-started/tekton-kubernetes" >}}) · [EKS / S3]({{< relref "/docs/getting-started/tekton-eks" >}})

## Read the plan {#review}

```bash
NS=platform-system
tekton_review_identity() {
  kubectl -n "$NS" get iacstack "$STACK" -o json |
    jq -er '.status.execution | select(.approval.pending and .approval.workflowUID==.workflowUID and (.approval.planID | length)>0)
      | [.workflowUID,.approval.planID] | join(":")'
}
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=5m
kubectl iacstack steps "$STACK" -n "$NS"
REVIEW=$(tekton_review_identity)
kubectl iacstack plan "$STACK" -n "$NS"
```

The v1 kit reports the operation, action counts and module and script commits. Also verify the intent, reviewed source and live target. Expect `create: 1` with `operation=apply` to create, `delete: 1` with `operation=destroy` to remove, or just `update: 1` to repair the tag. Stop on an error, uncertain target, expired review or mismatch.

## Approve only the reviewed snapshot {#tekton-approve}

To decline, replace `approve` with `reject`. A rejected plan does not create or destroy the target. Stop and inspect the outcome.

```bash
test "$(kubectl config current-context)" = "$CTX"
test -n "$REVIEW"
test "$REVIEW" = "$(tekton_review_identity)"
kubectl iacstack approve "$STACK" -n "$NS" --plan-id "${REVIEW#*:}"
kubectl -n "$NS" wait "iacstack/$STACK" --for=jsonpath='{.status.execution.closure}'=Confirmed --timeout=5m
kubectl -n "$NS" get iacstack "$STACK" -o json |
  jq -e --arg uid "${REVIEW%%:*}" '.status.execution | select(.workflowUID==$uid)
    | {result,reason,closure,workflowUID}'
kubectl iacstack status "$STACK" -n "$NS"
```

Require `Ready` for apply or `Destroyed` for removal, plus `Verified` and `Confirmed`. If the UID changed, inspect history. Diagnose with `kubectl iacstack logs "$STACK" -n "$NS" --step plan` or `--step apply`. The CustomRun gate has no pod of its own.

## Clean up the example {#cleanup}

Confirm the previous execution finished. For S3, stop the test timer first. Match the ServiceAccount UID or the group ID and VPC to the creation receipt. Request destruction using the same stack and state.

```bash
test "$(kubectl config current-context)" = "$CTX"
case "$PROFILE" in
  pvc) test "$(kubectl -n iacstack-quickstart get sa hello-stack -o jsonpath='{.metadata.uid}')" = "$SA_UID" ;;
  s3) test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
      test "$(aws ec2 describe-security-groups --group-ids "$SG_ID" --query 'SecurityGroups[0].VpcId' --output text)" = "$VPC_ID" ;;
  *) exit 1 ;;
esac
kubectl -n platform-system patch iacstack "$STACK" --type=merge \
  -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

Return to [review](#review) and approve the **new** destruction plan. Confirm `Destroyed / Verified / Confirmed` and target absence through the API. With `Retain`, deleting the stack alone leaves the resource behind. Keep receipts.

```bash
test "$(kubectl config current-context)" = "$CTX"
kubectl -n platform-system get iacstack "$STACK" -o json |
  jq -e '.status.execution | .result=="Destroyed" and .reason=="Verified" and .closure=="Confirmed"'
case "$PROFILE" in
  pvc) TARGET=$(kubectl -n iacstack-quickstart get sa hello-stack --ignore-not-found -o name)
       test -z "$TARGET" ;;
  s3) test "$(aws sts get-caller-identity --query Account --output text)" = "$AWS_ACCOUNT_ID"
      test "$(aws ec2 describe-security-groups --filters "Name=group-id,Values=$SG_ID" \
        --query 'length(SecurityGroups)' --output text)" = 0 ;;
  *) exit 1 ;;
esac
kubectl -n platform-system delete iacstack "$STACK"
kubectl -n "$EXEC" delete pipeline "$WF"
```

The platform removes only completed PipelineRuns, expired reviews, temporary permissions and dedicated volumes after checking ownership and locks. Keep the versioned bucket and shared EKS. Dispose only of the Kind cluster created for this test.


## Remove the disposable Kind cluster {#tekton-kind-cleanup}

Only for the Kind cluster created in this guide, confirm its name and context before removing the local cluster.

```bash
test "$(kubectl config current-context)" = kind-tekton-lab &&
  kind delete cluster --name tekton-lab --kubeconfig "$KUBECONFIG"
```

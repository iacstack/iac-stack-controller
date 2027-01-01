---
title: EKS · Lab cleanup
weight: 33
---

In the same terminal, verify the account, cluster, region and UIDs before destroying resources. If a run is active or its outcome uncertain, stop and preserve state.

```bash
kubectl config current-context
aws sts get-caller-identity --query Account --output text
kubectl get iacstacks -n iacstack-quickstart
```

## Optional queue {#queue}

Run only if you created `queue-stack`. Verify the UID and check that the test queue is empty.

```bash
kubectl patch -f queue-stack.yaml --type=merge -p '{"spec":{"lifecycle":{"destroy":true}}}'
```

```bash
kubectl wait -f queue-stack.yaml --for=jsonpath='{.status.execution.approval.pending}'=true --timeout=10m \
  -o jsonpath='{"WORKFLOW_UID="}{.status.execution.approval.workflowUID}{"\nPLAN_ID="}{.status.execution.approval.planID}{"\n"}' &&
  kubectl iacstack plan queue-stack -n iacstack-quickstart
```

Approve only removal of the example queue with the new ID. Expect `0 to add, 0 to change, 1 to destroy`.

```bash
kubectl iacstack approve queue-stack -n iacstack-quickstart --plan-id PLAN_ID
```

```bash
kubectl wait -f queue-stack.yaml --for=jsonpath='{.status.execution.result}'=Destroyed --timeout=10m &&
  kubectl get iacstack queue-stack -n iacstack-quickstart
kubectl get iacstack queue-stack -n iacstack-quickstart -o jsonpath='{.status.execution.workflowUID}{" "}{.status.execution.reason}{" "}{.status.execution.closure}{"\n"}'
```

Confirm `Verified` and `Confirmed` before deleting the intent.

```bash
kubectl delete -f queue-stack.yaml
```

## Example bucket and association {#eks-revoke-runner}

Complete [step 8]({{< relref "/docs/eks-labs/s3" >}}#cleanup) before deleting the intent. If you rejected creation, verify the example bucket does not exist.

```bash
kubectl delete -f stack.yaml
```

When no dependent stacks remain, check the ID created in step 4. Remove only an association you created for this lab.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id "$ASSOC_ID" --query 'association.[associationId,namespace,serviceAccount,roleArn]'
```

```bash
aws eks delete-pod-identity-association --cluster-name "$EKS_CLUSTER" --association-id "$ASSOC_ID"
```

## Dedicated lab installation {#platform-only}

If the controller and manifests are dedicated to this test, remove them after preserving evidence. Check that the `iacstack-quickstart` namespace and permissions are not shared.

```bash
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/v0.9.1/terraform-eks/$ENGINE_NS/workflow.yaml
kubectl delete -f https://raw.githubusercontent.com/iacstack/iac-stack-controller/{{% quickstart-ref %}}/website/static/examples/terraform-eks/$ENGINE_NS/resources.yaml
helm uninstall iacstack-controller -n iacstack-system
```

Preserve shared installations, the state bucket and any supplied role. For dedicated resources, remove run histories, review Secrets, PVCs and the engine after checking ownership. Retain state versions for the agreed period. Never delete active locks.

{{< lab-example "Optional · Remove the role created in step 4" >}}

Only for the temporary role created by this example. Verify the ARN and confirm that no other association uses the role.

```bash
[[ "$ROLE_NAME" == iacstack-lab-"$ENGINE_NS"-* &&
   "$ROLE_ARN" == "arn:aws:iam::$ACCOUNT_ID:role/$ROLE_NAME" ]] &&
aws iam detach-role-policy --role-name "$ROLE_NAME" --policy-arn arn:aws:iam::aws:policy/PowerUserAccess &&
aws iam delete-role --role-name "$ROLE_NAME"
```

{{< lab-example "end" >}}

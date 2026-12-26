---
title: Troubleshoot the EKS volume lab
description: Check the workflow, state volume, Pod Identity and managed decision.
weight: 14
---

Use the same terminal. Confirm the recorded execution and step name. If a name repeats, select its `NODE_ID` with `--node`. Keep all output private.

```bash
kubectl iacstack list -n platform-system
kubectl iacstack status "$STACK" -n platform-system
kubectl iacstack steps "$STACK" -n platform-system
kubectl iacstack artifacts "$STACK" -n platform-system
kubectl iacstack logs "$STACK" -n platform-system --step plan
kubectl -n argo-workflows get pods,pvc
```

| Symptom | Check |
|---|---|
| PVC `Pending` | With `WaitForFirstConsumer`, wait for the first pod. Inspect StorageClass, scheduling events and node availability in the volume's zone. Never delete state to resolve a scheduling issue. |
| `AccessDenied` | Check the account, region, runner service account, role and session tags in [setup]({{< relref "/docs/eks-labs" >}}#trust). |
| Claim failed | Check the `iacstack-sg-claim` RoleBinding in `platform-system` for `argo-workflows/iacstack-aws-sg`. |
| Missing approval or invalid digest | Check `iacstack-manual-aws-sg`, runner version, the current Workflow UID and reviewer access. Stop and repeat [review]({{< relref "/docs/eks-labs" >}}#review) only after fixing the mismatch. Never patch Argo nodes to approve. |
| `ExecutionMissing` | Preserve state. Confirm closure and check EC2 before considering a retry. |

## Least privilege {#least-privilege}

The sample policy still requires live EKS tests. Preserve `Project=iacstack-lab` and `Purpose=aws-sg-validation` through destruction. On a denial, identify the blocked action, resource and condition before revising the policy. In production, restrict EC2 actions to those required by the module and provider. Limit by region, VPC, resources and tags where supported. Test allowed and denied operations separately. Restrict who can run pods, mount state or read Workflows. Follow [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html).

## Other scenarios {#how-to-read-the-lab-files}

The [native approval]({{< relref "/docs/eks-labs/manual-approval" >}}), [direct apply]({{< relref "/docs/eks-labs/direct-composable" >}}) and [OPA]({{< relref "/docs/eks-labs/opa-composable" >}}) guides have a different setup. To reproduce them in a separate environment, follow the [previous guide](https://github.com/iacstack/iac-stack-controller/blob/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31/website/content/docs/eks-labs/_index.md). In step 2 of that guide, replace the `lab-assets` directive by extracting `website/static/examples/eks-lab` from the [matching archive](https://github.com/iacstack/iac-stack-controller/archive/c8cbcb7218f5af1790aa32e9e58da4d4e1ad7f31.zip).

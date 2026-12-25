---
title: Advanced S3 lab – Troubleshoot the manual EKS lab
description: Locate failed steps and check claim access, plan integrity and identity.
weight: 34
---

Start with the current execution. Check the `STEP` column before using logs. Select `--node` with the exact `NODE_ID` if names repeat. Keep all output private.

```bash
kubectl iacstack list -n "$NS"
kubectl iacstack status "$STACK" -n "$NS"
kubectl iacstack steps "$STACK" -n "$NS"
kubectl iacstack artifacts "$STACK" -n "$NS"
kubectl iacstack logs "$STACK" -n "$NS" --step plan
```

## Troubleshooting

| Symptom | What to check |
|---|---|
| `ExecutionFailed` | Use `steps` and `logs --step` on the failed execution. Check the first pod error. |
| `AccessDenied` | Identify the action, role and key. Check `terraform.tfstate`, `terraform.tfstate.tflock` with `use_lockfile=true`, artifacts and group tags separately. |
| `plan` returns 401, 403 or TLS errors | Check token expiry, RBAC, certificate and server access to `review.txt`. |
| `managedApproval: false` or `approval gate does not match the recorded Workflow` | Check the alias and template. Stop if the execution uses the legacy gate. Do not patch the Argo node manually. |
| Claim failed | Verify the `iacstack-sg-claim` RoleBinding in `platform-system`. It must refer to `argo-workflows/iacstack-aws-sg`. |
| Invalid intent | Match runner, plugin and chart to the same approved release. A v0.4 runner cannot read `intent.runRequest`. |

For a private CA, set `CURL_CA_BUNDLE` to the trusted certificate file. Never disable TLS verification. Only the dedicated Argo Server role should retrieve `review.txt` for reviewers. Avoid exposing the plan through Workflow status or logs. If a digest fails, stop and repeat [review]({{< relref "/docs/eks-labs/s3" >}}#review) only after resolving the mismatch.

## Least privilege for production {#least-privilege}

Scope the runner role to the resources used by this stack. The [sample policy](https://github.com/iacstack/iac-stack-controller/blob/86a2dcd60cee34e6fb7acea61059d04a92992c97/website/static/examples/eks-lab/sg-permissions.json) covers multiple labs and needs adjustment and EKS validation. Remove Direct permissions. Limit S3 listing to required prefixes, state reads and writes to the stack key, deletion to the `.tflock` object and artifact access to `artifacts/aws-sg/`. The Argo Server reader only needs the review text. Detach both FullAccess policies before testing restricted access.

Test with a separate restricted role. Verify the state key, lock contention and release, artifact write and review reads, EC2 tags and cleanup. Check denial outside the intended paths, VPC and tags. Review tag reuse across groups and scope any KMS access to the required key. [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)

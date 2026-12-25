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

## Permission boundaries and qualification {#least-privilege}

The [runner policy](https://github.com/iacstack/iac-stack-controller/blob/f3c666224de7881d96cb69c02d008fc1de344571/website/static/examples/eks-lab/quickstart-s3.json) assumes a new, private SSE-S3 bucket, one stack and the default Terraform workspace. Sharing this role exposes every execution of this lab. Restrict who can submit Workflows and use the service account.

- [Terraform](https://developer.hashicorp.com/terraform/language/backend/s3) reads and writes `states/manual-approval-security-group/terraform.tfstate`. Only its `.tflock` permits deletion. Never remove an active lock by hand.
- [Argo](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) uses a fixed region and no artifact garbage collection. The runner reads and writes `validated-source.tgz`, `workspace.tgz`, `plan.txt` and `review.txt` under `artifacts/aws-sg/<workflow UID>/`. The server role reads only reviews.
- [S3 listing](https://docs.aws.amazon.com/AmazonS3/latest/userguide/amazon-s3-policy-keys.html) is prefix-restricted. A [403 on HeadObject](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadObject.html) can mask a missing object. Check the exact key and role before changing any policy. A different encryption policy requires separate review of the key and permissions.

**Pending real EKS validation.** With the exact runner identity, exercise initial state creation, concurrent lock contention and release, artifact access through the CLI, approval, rejection, a second plan and verified destroy. Confirm denied access outside the permitted prefixes, VPC and tag conditions. Test forbidden operations against separate disposable fixtures. Never probe production state. Keep sanitized evidence of the action, role and result. Stop on any unexplained denial.

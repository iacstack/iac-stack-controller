---
title: OPA governance workflow
weight: 30
---

Start in the isolated cluster from [Install with Helm]({{< relref "/docs/getting-started/helm" >}}). In [Consumer examples]({{< relref "/docs/tutorials/consumer-examples" >}}), complete only the installation section. It downloads the manifests, registers the governed-lab alias and requires a default dynamic StorageClass. Keep the same context and working directory.

If you completed the manual tutorial, reuse its decision and apply only the auto and deny manifests below. A reconciled stack can return NoChanges.

## Run the three policy branches

Use fresh consumer stacks for the first-create outcomes. The release policy reads the mode, plan exit code, operation and count of deletions.

```bash
kubectl apply -f consumer-auto.yaml -f consumer-manual.yaml -f consumer-deny.yaml
kubectl -n platform-system get iacstack -w
```

| Stack | Decision | Expected target |
|---|---|---|
| consumer-auto | AutoApply | ConfigMap created after authorization and claim. |
| consumer-manual | RequireApproval | Waits at approval. Follow [Apply with approval]({{< relref "/docs/tutorials/manual-approval" >}}). |
| consumer-deny | Deny | Blocked / PolicyDenied. No apply or target. |

After the denied attempt finishes, compare the workflow phase, stack result and target in that order.

```bash
WF=$(kubectl -n platform-system get iacstack consumer-deny -o jsonpath='{.status.execution.workflow}')
kubectl -n argo-workflows get workflow "$WF" -o jsonpath='{.status.phase}{"\n"}'
kubectl -n platform-system get iacstack consumer-deny -o json | jq '.status'
kubectl -n iacstack-quickstart get cm consumer-deny --ignore-not-found
kubectl -n iacstack-quickstart get cm consumer-auto
```

## What OPA decided on real AWS plans

The EKS template evaluated AWS resource changes. These are recorded lab results. The commands above operate on ConfigMaps.

| Plan | Decision | Verification |
|---|---|---|
| Private S3 bucket | AutoApply | Verified. All four public access blocks enabled. |
| Public S3 bucket | Deny | Argo Succeeded. IaCStack Blocked / PolicyDenied. Apply skipped. HeadBucket returned 404. |
| VPC | RequireApproval | Verified / ManualApproval. EC2 confirmed the VPC after approval. |

![Governance review displaying the Deny decision]({{< site-asset "images/tutorials/opa-s3-deny.png" >}})

A successful workflow can finish by enforcing a denial. Look at the stack outcome to learn whether the change was applied. Later DriftCheck runs restored the VPC Name tag automatically and restored DNS hostnames after approval.

[Kind regression suite]({{< relref "/docs/operations/kind-test-suite" >}}) · [Cleanup and state ownership]({{< relref "/docs/operations/helm-lifecycle" >}})

---
title: EKS · Troubleshooting
weight: 34
---

Check the context, stack status and pods for the engine selected in the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}).

```bash
kubectl config current-context
kubectl iacstack status bucket-stack -n iacstack-quickstart
kubectl iacstack steps bucket-stack -n iacstack-quickstart
kubectl get pods,pvc -n "$ENGINE_NS"
```

## Access and execution {#least-privilege}

- **Missing credentials** — check the agent, session tags and [association]({{< relref "/docs/eks-labs/s3-setup" >}}#eks-identity). Pod Identity injects `AWS_CONTAINER_CREDENTIALS_FULL_URI` and `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` into new pods. Keep their values private.
- **AccessDenied** — check the role, bucket policy, KMS key and account. The runner must read state and manage the lock.
- **Pending or unwritable PVC** — check the default StorageClass, CSI and write access for UID 10001.
- **Missing plan** — check access to the Workflow in `argo` or review Secret in `tekton`. Verify the admitted Pipeline digest for Tekton v1.20.0.
- **Uncertain apply** — preserve volumes, state and versions. Check the actual resource before retrying.

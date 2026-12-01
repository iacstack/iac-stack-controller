---
title: Amazon EKS integration example
description: Use the same Kubernetes-native controller with AWS-specific runner integrations.
weight: 20
---

EKS is one possible hosting environment, not a controller dependency. Start with [Install with Helm]({{< relref "/docs/getting-started/helm" >}}) in an isolated existing EKS cluster and run the ConfigMap example first. The same chart, IaCStack CRD, Argo WorkflowTemplate and CLI apply. The ConfigMap lab uses a Kubernetes backend and does not require an AWS role in the runner.

## What changes when managing AWS infrastructure?

| Concern | EKS example |
| --- | --- |
| Controller | Same Helm chart and Kubernetes RBAC |
| Execution identity | Dedicated workflow ServiceAccount associated with a least-privilege IAM role using EKS Pod Identity or IRSA |
| State | Existing S3 backend configured by the workflow, with supported state locking and restricted key access |
| Workspace | Appropriate StorageClass (for example EBS CSI) or configured Argo S3 artifacts |
| Connectivity | Git, image/provider registries, Kubernetes API, required AWS endpoints |
| Governance | Same plan, policy, approval, claim and verification contract |

For the PVC-based consumer lab, ensure a default dynamic StorageClass and sufficient capacity. EKS Auto Mode and standard EBS CSI use different provisioners; follow the storage setup appropriate to your cluster. PVC creation may incur AWS charges.

## Example: assign identity to an AWS runner

This is an integration illustration for a pre-existing EKS cluster and IAM role, not a complete AWS provisioning lab. Use a dedicated ServiceAccount in the workflow namespace, not the controller's ServiceAccount. Configure the EKS Pod Identity Agent (where required), the IAM role trust and permissions in advance. Use placeholders for your own sandbox and approved IAM role.

```bash
aws eks update-kubeconfig --name YOUR_SANDBOX_CLUSTER --region YOUR_REGION
kubectl config current-context
kubectl -n argo-workflows create serviceaccount iacstack-aws
aws eks create-pod-identity-association \
  --cluster-name YOUR_SANDBOX_CLUSTER --region YOUR_REGION \
  --namespace argo-workflows --service-account iacstack-aws \
  --role-arn YOUR_APPROVED_ROLE_ARN
```

Register an alias that selects the trusted AWS WorkflowTemplate and this ServiceAccount. Supply its Argo task-result RBAC, scoped stack read/claim permissions if enabled, and a runner with compatible AWS SDK/provider support. Do not copy the ConfigMap lab's target allowlist or its Kubernetes backend into the AWS workflow unchanged. Resolve a real AWS account, region and backend binding, configure S3 locking, and verify identity before any mutation. The official runner does not include AWS CLI; add it if your scripts require it.

## Acceptance before applying

Use a sandbox account and an isolated state key. Check the effective AWS principal/account, region, backend locking, provider connectivity, plan and policy. Test a small approved resource create, update, no-change, external drift and teardown, and verify deletion and costs. This AWS resource lifecycle has not yet been executed as part of release acceptance. Do not treat the example as a certified EKS integration.

[AWS EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) · [IAM role association](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) · [EBS CSI storage](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html) · [Custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) · [Execution CLI]({{< relref "/docs/reference/execution-cli" >}})

---
title: EKS · Access and storage prerequisites
weight: 31
---

Use this with the [EKS Quickstart]({{< relref "/docs/eks-labs/s3" >}}) in the same Bash session. The operator needs chart and CRD installation, cluster and bucket inspection, `eks:CreatePodIdentityAssociation` and `iam:PassRole` for a new association. Only optional role creation requires role management.

## EKS Pod Identity {#eks-identity}

Use EKS Auto Mode or install the [Pod Identity Agent](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) on Linux nodes. Confirm access to GitHub, GHCR, image and provider registries, STS, S3 and optionally SQS. Use the engine namespace from step 2.

```bash
aws eks list-pod-identity-associations --cluster-name "$EKS_CLUSTER" \
  --namespace "$ENGINE_NS" --service-account iacstack-runner \
  --query 'associations[].associationId'
```

If you find an association, replace `EXISTING_ID` and verify its role. Stop on a mismatch. Preserve existing associations.

```bash
aws eks describe-pod-identity-association --cluster-name "$EKS_CLUSTER" \
  --association-id EXISTING_ID --query 'association.[namespace,serviceAccount,roleArn,disableSessionTags]'
```

## Runner role {#eks-runner-role}

The [trust policy](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html) uses `sts:AssumeRole` and `sts:TagSession` with cluster ARN, namespace and ServiceAccount tags. The [step 4 JSON]({{< relref "/docs/eks-labs/s3" >}}#step-4) is a template. Preserve existing trust for shared roles.

- **State** — allow bucket listing, reading and writing state under `states/`, and creating, reading and deleting `.tflock`. For SSE-KMS, check the key policy and permissions to encrypt, decrypt and generate data keys.
- **Resources** — allow creating, inspecting and deleting the example bucket and managing tags and public access blocks. For the optional example allow SQS queue and tag management. The operator needs bucket inspection and tagging for the drift exercise.
- **Other modules** — adjust permissions to the resources. `PowerUserAccess` is broad and does not guarantee IAM operations such as `iam:PassRole` for EC2 instance profiles. SCPs, boundaries and resource policies still apply.

## State bucket {#eks-bucket}

Use the cluster region. A location of `None` means `us-east-1`. Confirm `Enabled`, four `true` values and encryption. Do not reconfigure a shared bucket for this lab.

```bash
aws s3api get-bucket-location --bucket "$STATE_BUCKET" --expected-bucket-owner "$(aws sts get-caller-identity --query Account --output text)"
aws s3api get-bucket-versioning --bucket "$STATE_BUCKET" --query Status
aws s3api get-public-access-block --bucket "$STATE_BUCKET"
aws s3api get-bucket-encryption --bucket "$STATE_BUCKET"
```

## Working volume {#eks-manifests}

Use a private default StorageClass with dynamic ReadWriteOnce provisioning. Check CSI and scheduling in the same zone. The runner must write as UID/GID 10001. For Tekton on EBS, check `fsGroup: 10001` in the platform pod template if the volume is not writable. Each run volume holds the checkout, provider and plan. Durable state lives in the [S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3).

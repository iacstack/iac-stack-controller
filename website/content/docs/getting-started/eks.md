---
title: Amazon EKS Integration
description: Use the same Kubernetes-native controller with AWS-specific runner integrations.
weight: 30
---

**First Terraform run on AWS:** [Prepare EKS for the labs]({{< relref "/docs/eks-labs" >}}) → [1. Apply a security group directly]({{< relref "/docs/eks-labs/direct-apply" >}}) → [2. Apply with approval]({{< relref "/docs/eks-labs/manual-approval" >}}) → [3. Govern with OPA]({{< relref "/docs/eks-labs/opa-governance" >}}).

EKS is one possible hosting environment, not a controller dependency. Start with [Install on Kubernetes]({{< relref "/docs/getting-started/helm" >}}) in an isolated existing EKS cluster and run the ConfigMap example first. The same chart, IaCStack CRD, Argo WorkflowTemplate and CLI apply. The ConfigMap lab uses a Kubernetes backend and does not require an AWS role in the runner.

## What changes when managing AWS infrastructure?

| Concern | EKS example |
| --- | --- |
| Controller | Same Helm chart and Kubernetes RBAC |
| Execution identity | Dedicated workflow ServiceAccount associated with a least-privilege IAM role using EKS Pod Identity or IRSA |
| State | Existing S3 backend configured by the workflow, with supported state locking and restricted key access |
| Workspace and artifacts | Argo artifact repository in S3; temporary Pod-local workspace |
| Connectivity | Git, image/provider registries, Kubernetes API, required AWS endpoints |
| Governance | Same plan, policy, approval, claim and verification contract |

For the AWS integration, prefer S3 for both persistent state and inter-step artifacts; a shared PVC is not required. The generic ConfigMap/PVC tutorial is still available on a compatible Kubernetes sandbox, but it is not the reference architecture for EKS.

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

## Reference storage architecture: S3

Use **two separate buckets** (or separately governed prefixes) with independent permissions and retention policies. These snippets assume that the buckets already exist and that the runner uses the AWS SDK credential chain.

### Persistent IaC state

```hcl
terraform {
  backend "s3" {
    bucket       = "YOUR_STATE_BUCKET"
    key          = "states/sandbox/example/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
```

Use a unique key per stack, verify account/region/backend binding before execution, enable bucket versioning and encryption, block public access, and scope IAM to that state key and its lock object. The selected engine must support native S3 locking; do not disable locking to work around an error. Never expire live state with the artifact lifecycle rule.

### Ephemeral workflow artifacts

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: iacstack-artifact-repositories
  namespace: argo-workflows
data:
  aws-s3: |
    s3:
      bucket: YOUR_ARTIFACT_BUCKET
      endpoint: s3.amazonaws.com
      region: us-east-1
      useSDKCreds: true
```

```yaml
# In the AWS WorkflowTemplate spec:
artifactRepositoryRef:
  configMap: iacstack-artifact-repositories
  key: aws-s3
```

```yaml
# Plan template output (within templates):
outputs:
  artifacts:
    - name: workspace
      path: /workspace
      s3:
        key: "artifacts/{{workflow.uid}}/workspace.tgz"

# Apply template input (within templates):
inputs:
  artifacts:
    - name: workspace
      path: /workspace

# Apply step arguments:
arguments:
  artifacts:
    - name: workspace
      from: "{{steps.plan.outputs.artifacts.workspace}}"
```

These are configuration fragments, not a standalone deployable workflow. The plan step publishes a uniquely scoped workspace; later steps restore the exact reviewed plan at the same path, verify its hash and target binding, and claim authorization before mutation. Keep source, provider lock file and required execution metadata with the reviewed plan, but exclude state, credentials and unrelated files. Configure artifact permissions for the workflow executor using the same approved ServiceAccount identity; verify upload and download independently. Use encryption, private access and an expiration policy appropriate to approval windows and audit requirements. Do not delete an artifact while an approval is pending.

See [Workspace and artifacts]({{< relref "/docs/tutorials/workspace-artifacts" >}}). The controller never reads or stores the state or the binary plan.

## Acceptance before applying

Use a sandbox account and an isolated state key. Check the effective AWS principal/account, region, backend locking, provider connectivity, plan and policy. Test a small approved resource create, update, no-change, external drift and teardown, and verify deletion and costs. This AWS resource lifecycle has not yet been executed as part of release acceptance. Do not treat the example as a certified EKS integration.

[AWS EKS Pod Identity](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) · [IAM role association](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-association.html) · [Argo S3 artifact repository](https://argo-workflows.readthedocs.io/en/latest/configure-artifact-repository/) · [Terraform S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3) · [OpenTofu S3 backend](https://opentofu.org/docs/language/settings/backends/s3/) · [Custom runner]({{< relref "/docs/tutorials/custom-runner" >}}) · [Execution CLI]({{< relref "/docs/reference/execution-cli" >}})

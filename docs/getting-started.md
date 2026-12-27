# Get started with IaC Stack 0.8.0

Install the [kubectl plugin](https://iacstack.io/docs/getting-started/install-cli/) from the [v0.8.0 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.0). Verify the ZIP against the checksum file. Use the matching chart and runner. The [offline workflow exercise](https://iacstack.io/docs/getting-started/generate/) works without a cluster.

Choose a test environment. Argo Workflows is the default. Tekton Pipelines is experimental.

| Environment | Argo | Tekton | What changes |
| --- | --- | --- | --- |
| Kind | [Local cluster](https://iacstack.io/docs/getting-started/quickstart/) | [Local Pipeline](https://iacstack.io/docs/getting-started/tekton-kind/) | OpenTofu creates one ServiceAccount. State uses a PVC. |
| Existing Kubernetes | [Default StorageClass](https://iacstack.io/docs/getting-started/quickstart-kubernetes/) | [Selected StorageClass](https://iacstack.io/docs/getting-started/tekton-kubernetes/) | The same example uses dynamically provisioned storage. |
| EKS | [Argo and S3](https://iacstack.io/docs/eks-labs/s3/) | [Tekton and S3](https://iacstack.io/docs/getting-started/tekton-eks/) | Terraform creates one security group without rules. S3 stores state. AWS charges apply. |

Confirm the Kubernetes context, namespace, runner identity and backend before creating an intent. Argo uses a reviewed template. Tekton requires the [platform kit and extended runner](https://iacstack.io/docs/getting-started/tekton-setup/). Review the generated Pipeline, run the offline contract test and commit it before registration.

Read the plan for the current workflow UID. Approve or reject its exact plan ID. Verify the resource through its API and follow the guide through cleanup. With `Retain`, deleting the stack alone leaves the managed resource in place.

[Guias em português](https://iacstack.io/pt-br/docs/getting-started/) · [Managed approval](managed-approval.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Development tests](development-quickstart.md)

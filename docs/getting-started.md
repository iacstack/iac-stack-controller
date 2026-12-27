# Get started with IaC Stack 0.8.5

Install the [kubectl plugin](https://iacstack.io/docs/getting-started/install-cli/) from the [v0.8.5 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.8.5). Verify the ZIP against the checksum file. Use the matching chart and runner. The [offline workflow exercise](https://iacstack.io/docs/getting-started/generate/) works without a cluster.

Choose your workflow engine and backend from the [six Quickstarts](https://iacstack.io/docs/getting-started/). Argo Workflows is the default; Tekton Pipelines is supported and requires explicit configuration.

- **Kind · PVC:** Start with [Terraform and NGINX on Argo](https://iacstack.io/docs/getting-started/quickstart-nginx/) and correct replica drift. To create a ServiceAccount with OpenTofu, choose [Argo](https://iacstack.io/docs/getting-started/quickstart/#opentofu) or [Tekton](https://iacstack.io/docs/getting-started/tekton-kind/).
- **Kubernetes · PVC:** [Argo](https://iacstack.io/docs/getting-started/quickstart-kubernetes/) or [Tekton](https://iacstack.io/docs/getting-started/tekton-kubernetes/). Use the cluster StorageClass.
- **EKS · S3:** [Argo](https://iacstack.io/docs/eks-labs/s3/) or [Tekton](https://iacstack.io/docs/getting-started/tekton-eks/). Create one AWS security group without rules with Terraform. AWS charges apply.

Confirm the Kubernetes context, namespace, runner identity and backend before creating an intent. Argo uses a reviewed template. Tekton requires the [platform kit and extended runner](https://iacstack.io/docs/getting-started/tekton-setup/). Validate the generated Pipeline offline, review the rendered file and register it in the execution namespace.

Read the plan for the current workflow UID. Approve or reject its exact plan ID. Verify the resource through its API and follow the guide through cleanup. With `Retain`, deleting the stack alone leaves the managed resource in place.

[Guias em português](https://iacstack.io/pt-br/docs/getting-started/) · [Managed approval](managed-approval.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Development tests](development-quickstart.md)

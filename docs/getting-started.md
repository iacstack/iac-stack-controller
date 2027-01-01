# Get started with IaC Stack 0.9.1

Install the [kubectl plugin](https://iacstack.io/docs/getting-started/install-cli/#cli-091) from the [v0.9.1 release](https://github.com/iacstack/iac-stack-controller/releases/tag/v0.9.1). Verify the ZIP against the checksum file. Use the matching chart and runner. The [offline workflow exercise](https://iacstack.io/docs/getting-started/generate/) works without a cluster.

Use `iacstack.io/v1beta1` for Stacks. The optional [Composition quickstart](https://iacstack.io/docs/getting-started/composition-kind/) uses `iacstack.io/v1alpha1` for the catalog request.

Choose your workflow engine and backend from the [Quickstarts](https://iacstack.io/docs/getting-started/). Argo Workflows is the default; Tekton Pipelines is supported and requires explicit configuration.

- **Kind or existing test cluster · PVC:** Deploy NGINX with Terraform using [Argo](https://iacstack.io/docs/getting-started/quickstart/) or [Tekton](https://iacstack.io/docs/getting-started/tekton-kind/).
- **Kind + Ansible:** [Configure a local NGINX page](https://iacstack.io/docs/getting-started/ansible-kind/) and review drift on Argo or Tekton.
- **EKS · S3:** [Argo](https://iacstack.io/docs/eks-labs/s3/) or [Tekton](https://iacstack.io/docs/getting-started/tekton-eks/). Create a private S3 bucket with Terraform. AWS charges apply.

Confirm the Kubernetes context, namespace, runner identity and backend before creating an intent. The EKS lab uses Pod Identity and a private S3 state bucket with either engine. The Terraform guides use a published sample runner. The Ansible guide builds one on Kind. You can supply your own image and plugins.

Read the plan for the current workflow UID. Approve or reject its exact plan ID. Verify the resource through its API and follow the guide through cleanup. With `Retain`, deleting the stack alone leaves the managed resource in place.

[Guias em português](https://iacstack.io/pt-br/docs/getting-started/) · [Managed approval](managed-approval.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Development tests](development-quickstart.md)

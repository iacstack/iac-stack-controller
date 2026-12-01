# Get started

The quickstart reconciles a Kubernetes ConfigMap through an Argo workflow. It stores state in Kubernetes and uses OpenTofu by default. Terraform is available through a separate runner image.

1. Install Argo Workflows with its own Helm chart, or reuse an Argo installation that watches the workflow namespace.
2. Install [IaC Stack Controller with Helm](../charts/iacstack-controller/README.md). Pass the example values to register the `direct` alias.
3. Apply the example WorkflowTemplate, its ServiceAccount and RBAC, then create the first `IaCStack`. Change an input and check that reconciliation updates the ConfigMap.

Follow the [Helm-first quickstart](https://iacstack.github.io/iac-stack-controller/docs/getting-started/) to install the versioned OCI chart and GHCR images in Kind, or the [OCI installation guide](https://iacstack.github.io/iac-stack-controller/docs/getting-started/helm/) for an existing cluster. No local image build is required. For source builds, use the development test suite.

[Development test suite](development-quickstart.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Release roadmap](product-roadmap.md)

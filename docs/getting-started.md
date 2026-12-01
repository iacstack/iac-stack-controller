# Get started

The quickstart reconciles a Kubernetes ConfigMap through an Argo workflow. It stores state in Kubernetes and uses OpenTofu by default. Terraform is available through a separate runner image.

1. Install Argo Workflows with its own Helm chart, or reuse an Argo installation that watches the workflow namespace.
2. Install [IaC Stack Controller with Helm](../charts/iacstack-controller/README.md). Pass the example values to register the `direct` alias.
3. Apply the example WorkflowTemplate, its ServiceAccount and RBAC, then create the first `IaCStack`. Change an input and check that reconciliation updates the ConfigMap.

Use the [checkout quickstart](https://iacstack.github.io/iac-stack-controller/docs/getting-started/) to build the images locally and install the chart in Kind. When the versioned artifacts are published, follow the [OCI installation guide](https://iacstack.github.io/iac-stack-controller/docs/getting-started/helm/) to use the chart and images from GHCR.

[Development test suite](development-quickstart.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Release roadmap](product-roadmap.md)

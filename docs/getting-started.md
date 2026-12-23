# Get started

The quickstart reconciles a Kubernetes ConfigMap through an Argo workflow. It stores state in Kubernetes and uses OpenTofu by default. Terraform is available through a separate runner image.

1. Install Argo Workflows with its own Helm chart, or reuse an Argo installation that watches the workflow namespace.
2. Install [IaC Stack Controller with Helm](../charts/iacstack-controller/README.md). Pass the example values to register the `direct` alias.
3. Apply the example WorkflowTemplate, its ServiceAccount and RBAC, then create the first `IaCStack`. Change an input and check that reconciliation updates the ConfigMap.

Follow the [Kubernetes installation guide](https://iacstack.io/docs/getting-started/helm/) for chart `0.5.0` and images `v0.5.0`. Without a cluster, choose the optional [Kind quickstart](https://iacstack.io/docs/getting-started/quickstart/). No local image build is required. For source builds, use the development test suite.

[Development test suite](development-quickstart.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Release roadmap](product-roadmap.md)

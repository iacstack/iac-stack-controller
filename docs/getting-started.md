# Get started

The first tutorial takes you from an Argo Workflows installation to a reconciled `IaCStack`. It uses a ConfigMap as the managed resource and a Kubernetes backend to keep state between runs.

## Choose an installation path

- **Start in Kind.** Install a compatible release of Argo Workflows with its Helm chart, wait for its controller and CRDs to be ready, then install IaC Stack Controller with its own chart.
- **Use an existing Argo installation.** Verify which namespace Argo watches, then install IaC Stack Controller and configure it to submit workflows there.

After installing the controller, apply the direct WorkflowTemplate and its scoped ServiceAccount and RBAC, register the workflow alias, and create the sample stack. Inspect the resulting Workflow and the ConfigMap. Change an input in the stack and watch reconciliation update the ConfigMap.

## Try the source checkout

The release chart and tutorial manifests are planned. To run the development version now, use the [development quickstart on the standalone import branch](https://github.com/iacstack/iac-stack-controller/blob/codex/import-standalone-controller/docs/development-quickstart.md). It builds the images and exercises a stack with Argo Workflows in Kind. It also describes how to install the controller into an existing development cluster.

[Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Release roadmap](product-roadmap.md)

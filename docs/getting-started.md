# Get started

Start with the [Manual approval learning path](https://iacstack.io/docs/getting-started/manual-quickstart/). The goal is to inspect a plan, approve or reject it and verify the result. The simplified first-provisioning recipe with managed approval remains pending qualification; do not confuse the legacy native Argo gate with an `IaCStackApproval`.

Choose your environment:

| Environment | Current procedure | Limit |
| --- | --- | --- |
| Kind | [Local quickstart](https://iacstack.io/docs/getting-started/quickstart/) and [manual exercise](https://iacstack.io/docs/kind-labs/#1-manual-approval) | Direct bootstrap uses v0.6.0; the older manual exercise has its own compatibility versions. |
| Existing Kubernetes | [Helm installation](https://iacstack.io/docs/getting-started/helm/) | v0.6.0 direct sample; register a compatible managed workflow separately. |
| EKS | [Preparation](https://iacstack.io/docs/eks-labs/) and [manual lab](https://iacstack.io/docs/eks-labs/manual-approval/) | Real AWS resources; legacy gate and older runner pins; the streamlined v0.6 manual path and minimum IAM policy have not been qualified. Direct is not a prerequisite. |

Check the current cluster, chart and runner versions, alias, execution namespace, workload identity and state/artifact backend. The controller chart does not install an execution template or provide cloud credentials. Helm values contain the complete alias catalog; preserve existing entries on upgrades.

The [operator CLI](https://iacstack.io/docs/reference/operator-cli/) follows stack status, steps and logs and can submit a compatible managed decision. The existing source-build installation requires Go; no standalone distribution is promised here. Built-in kubectl can inspect the Kubernetes resources without the plugin. The [managed approval contract](managed-approval.md) is a separate configuration reference.

[Development test suite](development-quickstart.md) · [Workflow examples](workflow-examples.md) · [API reference](api-reference.md) · [Documentation acceptance](documentation-acceptance.md)

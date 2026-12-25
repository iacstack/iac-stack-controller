# IaC Stack Controller Helm chart

<img src="../../website/static/brand/logo.svg" alt="IaC Stack Controller" width="300" />

This chart installs the IaCStack, approval, reconcile-slot and individual run-request CRDs, controller Deployment, immutable configuration, controller ServiceAccount, controller RBAC, and ClusterIP metrics Service. Install Argo Workflows independently and ensure it watches the namespaces declared in `workflows`. Apply your WorkflowTemplates and executor identities separately.

## Install

Use the chart's version and the corresponding images from the same release. These commands use chart `0.6.0` and app `v0.6.0`, matching this chart's metadata. Release images target Linux/amd64.

```bash
helm upgrade --install iacstack-controller oci://ghcr.io/iacstack/charts/iacstack-controller \
  --version 0.6.0 --namespace platform-system --create-namespace \
  --values values.yaml --wait --timeout 4m
```

Supply your integrations in `values.yaml`. The shipped default references an `iacstack` WorkflowTemplate and an `iacstack-executor` ServiceAccount in `argo-workflows`. For the v0.7 development labs, review the [manual Kubernetes values](../../website/static/examples/kind-lab/quickstart-values.yaml) or [manual EKS values](../../website/static/examples/eks-lab/quickstart-values.yaml). Keep the full alias list on upgrade. Helm replaces lists, including when reusing values. The [direct example values](../../website/static/examples/quickstart/controller-config.yaml) register the direct example instead. The [Helm-first quickstart](https://iacstack.io/docs/getting-started/) includes a complete workflow using release images. For local builds, see the [development quickstart](../../docs/development-quickstart.md).

| Value | Behavior |
| --- | --- |
| `image.repository`, `image.tag`, `image.digest` | The tag defaults to `appVersion`. Set a digest to pull by digest. |
| `image.pullPolicy`, `imagePullSecrets` | Configure how the controller Pod pulls its image and which registry Secrets it uses. |
| `replicaCount`, `controller.workers`, `controller.leaderElection` | Set deployment size, concurrency, and leader election. Keep election enabled when using multiple replicas. |
| `controller.watchAllNamespaces` | Defaults to `true` in v0.3.0. Set `false` to watch only the stack namespace. |
| `controller.stackNamespace` | Watched namespace in restricted mode and location of the leader-election lease in either mode. Defaults to the release namespace. Create it first when it differs. |
| `workflows`, `defaultWorkflow` | Register aliases with namespaces, WorkflowTemplates, execution identities, and execution contracts. With one alias the default can be implicit. |
| `serviceAccount.create`, `serviceAccount.name` | Use the release name by default or bind an existing controller ServiceAccount in the release namespace. |
| `resources`, `logLevel` | Set container requests and limits and the controller log level. |

With cluster-wide observation the chart grants the controller cluster-scoped stack access; restricted mode grants it access in `controller.stackNamespace`. The default alias uses `namespaceMode: stack`. Argo must watch those namespaces, and each must have the referenced WorkflowTemplate and runner ServiceAccount with task-result, backend, target and applicable authorization-claim access. Explicit `namespace` entries continue to run in their fixed namespaces. Observation scope does not change the configured execution namespace. Metrics are served at `<release>-metrics:8080/metrics` inside the cluster.

## Change or add an alias

The `workflows` array is a static catalog in Helm values. A WorkflowTemplate by itself does not register its alias. Maintain the complete catalog in version control and inspect the rendered values before the upgrade. Helm replaces lists rather than appending new entries; `--reuse-values` is not an alias-merge mechanism. Drain active attempts before changing integration settings, preserve the default alias and check references to existing stacks. A separate dynamically reloaded registry is not part of this chart contract.

See the [Manual approval learning path](https://iacstack.io/docs/getting-started/manual-quickstart/) for the recommended journey; the chart's direct example remains an alternative and does not implement managed approval by itself.

## Manage the CRD and upgrades

The canonical schemas are in `config/crd/`. Refresh every corresponding copy in `charts/iacstack-controller/crds/` when those sources change. CI compares the files byte for byte and verifies installation/RBAC parity.

Helm installs the CRDs on a fresh install. Use `--skip-crds` when the CRD is managed separately. When schemas change, apply every target release CRD explicitly before upgrading the controller, including `run-request.yaml` for the additive individual-request API. [Request contract and authorization boundary](../../docs/run-request-api.md). Helm rollback and uninstall preserve the CRD and existing IaCStacks. Drain active workflows before changing integration settings. [Upgrade, rollback, and uninstall guide](https://iacstack.io/docs/operations/helm-lifecycle/)

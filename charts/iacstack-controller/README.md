# IaC Stack Controller Helm chart

<img src="../../website/static/brand/logo.svg" alt="IaC Stack Controller" width="300" />

**v0.8.7 candidate.** The packaged chart receives its version and appVersion at build time. Rendering the source directory directly retains the older metadata. Wait for a qualified release before installing its OCI chart and matching Linux amd64 or arm64 images. The chart installs the controller, immutable configuration, controller ServiceAccount and RBAC, ClusterIP metrics Service and seven CRDs. Install the execution engine, trusted templates, runner identity, state and artifact storage separately.

## Preview the manual approval configuration

Follow the [Helm profile for OpenTofu](../../website/content/docs/getting-started/helm.md) for a fresh isolated cluster. After the preflight and Argo installation, these [manual values](../../website/static/examples/kind-lab/quickstart-values.yaml) restrict observation to `platform-system` and allow one native profile. Skip this step if the guide already installed the controller.

```bash
# Preview from the repository root while the package awaits qualification.
helm template iacstack-controller charts/iacstack-controller \
  --namespace platform-system \
  --values website/static/examples/kind-lab/quickstart-values.yaml
```

Rendering leaves the cluster unchanged. After installing the qualified chart, continue with the template and [stack](../../website/static/examples/kind-lab/quickstart-stack.yaml) in the guide. `spec.workflowRef.name: iacstack-kind-review` selects the trusted WorkflowTemplate by name. The profile fixes `argo-workflows` and `iacstack-quickstart` as the execution namespace and ServiceAccount. The [EKS sandbox profile](../../website/static/examples/eks-lab/quickstart-native.yaml) uses a separate account.

| Value | Behavior |
| --- | --- |
| `image.repository`, `image.tag`, `image.digest` | The tag defaults to `appVersion`. Set a digest to pull by digest. |
| `image.pullPolicy`, `imagePullSecrets` | Configure how the controller Pod pulls its image and which registry Secrets it uses. |
| `replicaCount`, `controller.workers`, `controller.leaderElection` | Set deployment size, concurrency, and leader election. Keep election enabled when using multiple replicas. |
| `controller.watchAllNamespaces` | Defaults to `true`. Set `false` to watch only the stack namespace. |
| `controller.stackNamespace` | Watched namespace in restricted mode and location of the leader-election lease in either mode. Defaults to the release namespace. Create it first when it differs. |
| `nativeWorkflows` | Optional list of fixed profiles. Use one per `stackNamespace` with `namespace`, `serviceAccountName` and optionally `engine`, Argo parameter mappings or an isolated `check` profile. Default `[]`. |
| `workflows`, `defaultWorkflow` | Register aliases with namespaces, WorkflowTemplates, execution identities, and execution contracts. With one alias the default can be implicit. |
| `serviceAccount.create`, `serviceAccount.name` | Use the release name by default or bind an existing controller ServiceAccount in the release namespace. |
| `resources`, `logLevel` | Set container requests and limits and the controller log level. |

## Resolve a workflow name

A static alias in `workflows` always takes precedence. A failed static lookup or unavailable alias blocks the attempt. Never fall through to a same-name native definition. Check collisions before removing an alias. Supply either `workflowRef` or its alias `pipelineRef`. Omitting both requires a static default. A fresh installation with empty lists creates a native Argo profile in `argo` for the external account `iacstack-runner`. On upgrade, supply reviewed values explicitly. The historical alias `iacstack` and account `iacstack-executor` apply only when configured. Use an explicit `namespace` for fixed placement.

With `nativeWorkflows`, a name outside the static catalog resolves to a WorkflowTemplate (Argo) or Pipeline (Tekton, experimental) in the configured namespace. Set `workflows: []` for native-only operation and supply names explicitly. The controller watches native definitions and checks the live object and runner identity at reservation. Adding a compatible definition needs no Helm change. Reserve writes for trusted maintainers. Use external admission to constrain names, sources, inputs and images. Protect runner permissions and require the execution contract for approval, review integrity and technical claims.

Changing profiles or static integrations requires a Helm update. Drain attempts, check for name collisions and supply complete reviewed values. Helm replaces arrays even with `--reuse-values`. The controller's watch scope and execution placement are independent. Metrics are served inside the cluster at `<release>-metrics:8080/metrics`.

## Upgrade from v0.6.0

Both versions use seven CRDs. Freeze publishers and writers before introducing [native JSON inputs](../../docs/design/rfc-009-execution-identity-and-native-inputs.md) or [marked Tekton definitions](../../docs/design/rfc-010-tekton-task-roles.md). Upgrade readers first. Before reverting, drain attempts, restore literal profiles, check retained requests and status snapshots and verify compatible bindings. Keep [source schemas](../../config/crd/) and chart copies byte-identical. Have the current CRD owner apply the verified target schemas in place before upgrading Helm. Helm skips existing CRDs. Verify original UIDs, state lineage, existing aliases and execution identities. Keep the upgraded CRDs on rollback. Never roll back to a controller that cannot enforce active native bindings or `driftCheckMode: ReadOnly`. Retain logs and artifacts separately from backend state. [Upgrade, rollback and uninstall](../../website/content/docs/operations/helm-lifecycle.md)

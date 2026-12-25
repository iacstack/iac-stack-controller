# IaCStack API reference

**v0.7.0 preview.** Wait for qualification and publication of the packages. v0.6.0 already includes these seven CRDs. Upgrade the schemas before enabling the new options.

## Seven namespaced resources

All use `iacstack.io/v1alpha1`. Apply the matching CRDs before upgrading the controller. Permissions are separate for each kind. Grant only the verbs and namespaces required by the caller.

| Kind | When to use it |
| --- | --- |
| `IaCStack` | Persistent intent, workflow reference and lifecycle. Read status for observations and conditions. |
| `IaCStackReconcileRequest` | Ask a continuous stack to reconcile. The named slot coalesces advances of `spec.sequence` and binds to `spec.stackUID`. |
| `IaCStackRunRequest` | Submit an individual immutable OnDemand operation with a pinned stack reference and validated `runtimeOverrides`. Inspect its own status. |
| `IaCStackApproval` | Record a decision for the specific stack UID, execution UID, node and plan. Include `reviewDigest` when required by the integration. |
| `IaCStackClaim` | A trusted runner requests a technical claim against a specific grant. Reserve this permission for the integration. |
| `IaCStackRetryRequest` | Ask for a new attempt of an eligible failure. The immutable request preserves origin, snapshot, stack identity and failed execution. A terminal RunRequest stays closed. |
| `IaCStackCheckRequest` | Pin a read-only check to a stack revision and integration. Read its receipt. Stale targets and unsupported integrations must not fall back to Apply. |

### Select a workflow

In the [manual example](https://github.com/iacstack/iac-stack-controller/blob/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/kind-lab/quickstart-stack.yaml), `spec.workflowRef.name: iacstack-kind-review` names a WorkflowTemplate. The [profile](https://github.com/iacstack/iac-stack-controller/blob/344e9faa0f79b52106ef1fda661d081b6de57a84/website/static/examples/kind-lab/quickstart-values.yaml) maps the stack namespace to one execution namespace, engine and runner ServiceAccount. Argo is the default. A Tekton profile resolves a Pipeline and remains experimental.

1. A matching static alias in `workflows` has precedence. Omitting `workflowRef` requires a static default.
2. Otherwise, an explicit name uses the `nativeWorkflows` profile for the stack namespace. Native lookup is opt-in. There is no registry CRD or cross-namespace search.
3. Native resolution checks the live template against the cache and records its UID, digest and runner account UID for the attempt. A missing or stale definition blocks a new launch. Limit template authors through RBAC. Enforce allowed names, images, input values and source repositories through external admission policies.

### Periodic drift and retention

Under `spec.reconciliation`, set either `driftCheckInterval` or `driftCheckSchedule` with a five-field cron and IANA time zone. Use `Continuous` for scheduling. `OnDemand` rejects schedules and `driftCheckMode`.

| `driftCheckMode` | When a check is due |
| --- | --- |
| `Reconcile` (default) | Runs the governed drift workflow. A window limits the start of periodic remediation. Approval and technical claim rules still apply. |
| `ReadOnly` | Requests an isolated `IaCStackCheckRequest`. Requires a verified base and `status.capabilities.check: true`. An unsupported integration blocks with `UnsupportedIntegration`. No Apply or fallback. |

`ReadOnly` applies only to the timer. Creation, changes to desired infrastructure and explicit reconciliation keep their own behavior. `status.check` carries the check observation. `status.lastScheduledCheckTime` tracks the cadence, including refused occurrences. It does not prove success. `status.capabilities.check: false` can coexist with a normal `DriftCheck` workflow.

`Retain` controls infrastructure ownership on stack deletion. Execution history depends on retained engine objects for that stack UID. Logs and artifacts have separate lifetimes and permissions. Preserve required evidence privately before cleanup.

### Dependencies

`spec.dependsOn[].checkOnOutputChange: true` opts into checks after a verified change of comparable output evidence on that direct dependency. The first digest establishes a baseline. An impact query lists potential descendants visible in the namespace. It cannot establish a downstream change.

### Reading a result

Compare `metadata.generation` and `status.observedGeneration`. In `kubectl iacstack status -o json`, read `execution` and `capabilities` at the top level. The raw resource nests them under `status`. The CLI returns a projection of the resource.

- `execution.workflowUID` identifies the observed native attempt. `closure` can be `Active`, `Confirmed` or `Unknown`. A blocked request may have confirmed closure. A missing execution or uncertain outcome is insufficient evidence of completion.
- `execution.retryEligible` can be true, false or absent. Inspect `execution.retryBlockedReason` when present. Recheck the UID before submitting. RBAC and live preconditions still apply.
- `execution.nextAllowedWindow` is a calculable UTC opening in RFC 3339 for periodic remediation. Absence supplies no opening time. Deny takes precedence. An explicit request follows its own governance.
- `capabilities` describes the registration as observed. Missing and false are distinct. Capability data cannot prove runtime readiness or authorize an action.

Inspect first. These commands only read resources.

```sh
kubectl iacstack status consumer -n team -o json
kubectl iacstack impact source -n team -o json
kubectl get iacstackcheckrequests,iacstackretryrequests -n team
```

Choose the applicable request below. Each command creates a resource. A check requires a compatible read-only integration. For retry, use the exact UID of the confirmed failed attempt.

```sh
kubectl iacstack check consumer --name inspect-42 -n team -o json
kubectl iacstack retry consumer -n team --execution-uid "$FAILED_UID" -o json
```

## Direct module inputs

The following stack supplies string values that a registered workflow maps to IaC module variables. Use a trusted repository, pinned revision and authorized integration. The static aliases below are examples and must exist in your installation.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: app-compute
spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/compute
    version: v1.0.0
  workflowRef:
    name: direct
  inputs:
    instance_type: t3.medium
    instance_count: "3"
```

## Higher-level intent

The following example describes an EKS stack that uses an existing IaC repository, a governed execution workflow, and a network dependency.

```yaml
apiVersion: iacstack.io/v1alpha1
kind: IaCStack
metadata:
  name: eks-production

spec:
  sourceRef:
    repository: https://github.com/org/infrastructure.git
    path: stacks/eks
    version: v1.0.0

  workflowRef:
    name: governed

  inputs:
    entity: br
    environment: prod
    region: us-east-1

  dependsOn:
    - name: network-production

  suspend: false

  reconciliation:
    driftCheckInterval: 24h
    retryPolicy:
      strategy: ExponentialBackoff
      interval: 30s
      maxInterval: 10m
      maxRetries: 3

  lifecycle:
    destroy: false
    deletionPolicy: Retain
```

| Field | Purpose |
| --- | --- |
| `sourceRef` | Identifies the existing IaC source, path, and revision. The workflow resolves and pins the effective revision. |
| `workflowRef` | Selects a static alias or a native name within the approved profile. Omission requires a static default. |
| `inputs` | Supplies user-defined data to the execution workflow without imposing tool-specific semantics. The current format is a map of string values. |
| `dependsOn` | Declares prerequisite stacks in the same namespace. |
| `suspend` | Controls whether new reconciliation attempts may be scheduled. |
| `reconciliation` | Configures periodic drift checks and retry behavior. |
| `lifecycle` | Expresses explicit destruction intent and the policy for deleting the stack resource. |

The `deletionPolicy` field uses `Retain` as the safe default and `Destroy` to request governed teardown upon deletion. Setting `destroy: true` expresses explicit destruction intent while the stack resource still exists. Neither setting bypasses workflow governance or grants implicit authorization to modify infrastructure.

## Namespaces

An IaCStack is namespaced; stacks with the same name in different namespaces are separate resources. Dependencies still resolve within the stack namespace. Starting with v0.3.0, the controller Helm chart watches all namespaces by default; set `controller.watchAllNamespaces: false` to restrict it to `controller.stackNamespace`. A registered workflow alias uses its fixed `namespace` when specified, or the stack namespace with `namespaceMode: stack`. This choice does not isolate Terraform/OpenTofu state or cloud resources; configure distinct backend keys and target ownership where appropriate.

## Reconciliation triggers

Use an interval or opt in to five-field cron with a separate IANA time zone. The named request slot initiates governed reconciliation independently of the timer. See [reconciliation triggers](reconciliation-triggers.md) for RBAC, scheduling semantics and upgrade requirements.

## Input mapping

The controller passes the declared inputs to the execution workflow. It does not interpret them as Terraform variables or enforce a specific infrastructure configuration model.

For teams using centralized configuration, the workflow can use identifiers such as `entity` and `environment` to resolve the appropriate configuration files, backend, and target.

For teams using traditional IaC inputs, a compatible workflow can instead map the supplied values directly to the module's variables.

```yaml
# Alternative inputs for a workflow that maps them to module variables.
inputs:
  instance_type: t3.medium
  instance_count: "3"
  enable_monitoring: "true"
```

The workflow is responsible for validation and any conversion to the types expected by the IaC tool. Credentials and sensitive values should be obtained through authorized secret mechanisms, not embedded in the stack inputs.

[Lifecycle and drift](concepts.md#lifecycle-and-drift) · [Workflow walkthroughs](workflow-examples.md)

## OnDemand operations

`spec.reconciliation.mode: OnDemand` records the definition without running on creation, edits or a drift timer. Submit a separate immutable `IaCStackRunRequest` for an operation; `Continuous` remains the default. `allowedOverrides` constrains temporary values for existing string inputs and never grants target permission. Use Retain without destruction or drift schedules. See the [individual-request API contract](run-request-api.md) and [Day-2 guide](https://iacstack.io/docs/tutorials/ondemand-day2/).

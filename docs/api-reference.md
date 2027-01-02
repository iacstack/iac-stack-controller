# IaCStack API reference

**v0.9.1.** The chart installs seven CRDs. [Browse all field tables generated from the schemas](https://iacstack.io/docs/reference/iacstack-api/#fields). Upgrade the schemas before enabling the new options.

## Seven namespaced resources

In v0.9.1, use `iacstack.io/v1beta1` for all seven. The storage version remains `iacstack.io/v1alpha1`. Apply the matching CRDs before upgrading the controller. Permissions are separate for each kind. Grant only the verbs and namespaces required by the caller.

| Kind | When to use it |
| --- | --- |
| `IaCStack` | Persistent intent, workflow reference and lifecycle. Read status for observations and conditions. |
| `IaCStackReconcileRequest` | Ask a continuous stack to reconcile. The named slot coalesces advances of `spec.sequence` and binds to `spec.stackUID`. |
| `IaCStackRunRequest` | Submit an immutable operation in Continuous or OnDemand with a pinned stack reference and validated `runtimeOverrides`. Inspect its own status. |
| `IaCStackApproval` | Record a decision for the specific stack UID, execution UID, node and plan. Include `reviewDigest` when required by the integration. |
| `IaCStackClaim` | A trusted runner requests a technical claim against a specific grant. Reserve this permission for the integration. |
| `IaCStackRetryRequest` | Ask for a new attempt of an eligible failure. The immutable request preserves origin, snapshot, stack identity and failed execution. A terminal RunRequest stays closed. |
| `IaCStackCheckRequest` | Pin a read-only check to a stack revision and integration. Read its receipt. Stale targets and unsupported integrations must not fall back to Apply. |

### Select a workflow

The [Kind Quickstart](https://iacstack.io/docs/getting-started/quickstart/) uses the `terraform-manual` alias with an Argo WorkflowTemplate or a Tekton Pipeline. The stack namespace and execution namespace are separate.

1. A matching static alias in `workflows` has precedence. Omitting `workflowRef` requires a static default.
2. Otherwise, an explicit name uses the `nativeWorkflows` profile for the stack namespace. Native lookup is opt-in. There is no registry CRD or cross-namespace search.
3. Native resolution checks the live template against the cache and records its UID, digest and runner account UID for the attempt. A missing or stale definition blocks a new launch. Limit template authors through RBAC. Enforce allowed names, images, input values and source repositories through external admission policies.

A failed static binding blocks native lookup. Selecting a profile never grants permission to publish or run arbitrary code. [Tekton task roles](design/rfc-010-tekton-task-roles.md) belong to the trusted Pipeline. Do not pass a role through inputs or overrides.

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

### Public outputs and execution metadata

A producer can declare `spec.outputs: [vpc_id]`. After a confirmed base run, check `status.outputPublication.state` before using `status.outputs.vpc_id`. Only a `Fresh` publication from a ready, unsuspended producer can supply a new reference. A `Stale` value may still be visible. A confirmed destroy clears the publication.

To consume the value, use a `ControllerClaimV1` integration and add the producer to `spec.dependsOn` in the same namespace. The example passes the original JSON value to the consumer's `network_id` input.

```yaml
spec:
  dependsOn:
    - name: network
  inputRefs:
    network_id:
      stack: network
      output: vpc_id
```

Leave `network_id` out of `spec.inputs` and `spec.allowedOverrides`. A changed output alone never starts an Apply. Reconcile the consumer to pick up the change. Destroy uses the last successfully applied values.

Use `spec.executionData` to select public environment variables for the runner to collect. Inspect `status.executionData` and `status.executionDataPublication` for values and provenance. These fields have no effect on inputs or authorization. Keep secrets out of both collections. See the [runner flags and limits](iacstack-execution-contract.md).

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
apiVersion: iacstack.io/v1beta1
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
apiVersion: iacstack.io/v1beta1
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
| `inputs` | A JSON object of workflow-defined data. Omission produces `{}` in the envelope. |
| `dependsOn` | Declares prerequisite stacks in the same namespace. |
| `suspend` | Controls whether new reconciliation attempts may be scheduled. |
| `reconciliation` | Configures periodic drift checks and retry behavior. |
| `lifecycle` | Expresses explicit destruction intent and the policy for deleting the stack resource. |

The `deletionPolicy` field uses `Retain` as the safe default and `Destroy` to request governed teardown upon deletion. Setting `destroy: true` expresses explicit destruction intent while the stack resource still exists. Neither setting bypasses workflow governance or grants implicit authorization to modify infrastructure.

## Namespaces

An IaCStack is namespaced; stacks with the same name in different namespaces are separate resources. Dependencies still resolve within the stack namespace. The controller Helm chart watches all namespaces by default; set `controller.watchAllNamespaces: false` to restrict it to `controller.stackNamespace`. A registered workflow alias uses its fixed `namespace` when specified, or the stack namespace with `namespaceMode: stack`. This choice does not isolate Terraform/OpenTofu state or cloud resources; configure distinct backend keys and target ownership where appropriate.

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

## Native JSON inputs

Version 0.8.5 keeps `iacstack.io/v1alpha1`. Supply a JSON object in `spec.inputs`. The workflow receives the effective object at `intent.inputs`. Omit `inputs` for `{}`. This fragment requires a workflow that accepts these five names.

```yaml
spec:
  inputs:
    replicas: 2
    enabled: true
    zones: [east, west]
    sizing: {cpu: 0.5, memory: 512}
    code: "001"
```

- Use up to 32 top-level names, eight levels of nesting and 256 Unicode characters per string value. Each top-level value starts at depth 1. The canonical JSON object must fit in 32 KiB. No `null` is valid at any depth. For compatibility, a string-only map may exceed 32 KiB after JSON escaping if the entire request still fits the original 64 KiB limit.
- Before reservation, the controller checks the 65,536-byte limit on the complete JSON request, including identity, individual request metadata, `binding` and `pinnedReference` when present. For `RequestTooLarge`, reduce the data and correct the spec. No new sequence is consumed. A rejected `IaCStackRunRequest` stays terminal (`NotStarted`). Submit a new name against the current generation.
- Use integers from −9007199254740991 to 9007199254740991 and finite binary64 fractions in that range. Use positive zero and avoid `-0.0`. `1` and `1.0` compare equal. `"1"` remains a string. Quote identifiers and exact decimal strings.
- Arrays retain order. Object key order does not matter. The controller never parses JSON embedded in a string.
- Validate names, types and domain constraints in the trusted workflow. Keep credentials out of inputs, overrides and snapshots. Readers of these resources may see their contents.

[Execution contract](iacstack-execution-contract.md) · [ADR 0018](adr/0018-native-json-inputs.md) · [Upgrade and rollback](../website/content/docs/operations/helm-lifecycle.md)

[Lifecycle and drift](concepts.md#lifecycle-and-drift) · [Workflow walkthroughs](workflow-examples.md)

## Upgrade and rollback

Upgrade all seven CRDs in place and align clients, controller and runners before admitting non-string values. Block incompatible writes while a string-only reader remains. Before rolling back, drain attempts, freeze writers and protect a backup. From a reviewed v0.8.5 checkout, check both kinds across all namespaces including retained requests and snapshots in status.

```bash
set -eo pipefail
kubectl get iacstacks,iacstackrunrequests -A -o json | python3 tests/acceptance/check_legacy_inputs.py
```

Stop on missing permissions, incomplete input or any incompatible value. Preserve evidence and recover forward. This check cannot establish compatibility of native references, schedules, bindings or state. Follow the [full procedure](../website/content/docs/operations/helm-lifecycle.md#check-retained-inputs-before-rollback-legacy-inputs).

## OnDemand operations

`spec.reconciliation.mode: OnDemand` records the definition without running on creation, edits or a drift timer. Submit a separate immutable `IaCStackRunRequest` for an operation; `Continuous` remains the default. `allowedOverrides` constrains temporary values for existing inputs of the same JSON type and never grants target permission. Use Retain without destruction or drift schedules. See the [individual-request API contract](run-request-api.md) and [Day-2 guide](https://iacstack.io/docs/tutorials/ondemand-day2/).

## Operational status in v0.9.1

Read `.status.summary` on an IaCStack or `.summary` in the plugin's status JSON. The Controller separates the human vote (`approval`) from delivery to the workflow (`delivery`), authorization to write (`authorization`) and the observed result (`effect`). None of these fields is a grant. Missing or stale evidence cannot establish success.

On an IaCStackComposition, check `.status.phase`, `.status.counts`, `.status.children` and `.status.nextAction` together. A pending review can take precedence over `DriftDetected`. Inspect the affected child's current drift observation. See the [field contract](operational-status-v0.9.1.md) and [two-Stack Kind example](https://iacstack.io/docs/getting-started/composition-kind/).

## Optional resources and projections in v0.9.0

The existing seven resources serve `iacstack.io/v1alpha1` and `iacstack.io/v1beta1` with alpha storage. The [optional composition CRD](../charts/iacstack-controller/optional/iacstackcomposition.yaml) serves only `iacstack.io/v1alpha1`. Use namespaced `iacstackcompositions`. Read [setup and examples](platform-090-en.md) and the [client vectors](../tests/contract/conformance/platform-v1/) before enabling either extension.

| Object | Write through the approved channel | Read and verify |
|---|---|---|
| `IaCStackComposition` | `spec.templateRef.name/version/digest`, declared `parameters` and optional `suspend`. Change version and digest together. The offering name is immutable. | `status.template`, `renderDigest`, `observedGeneration`, `conditions`, `phase`, `reason`, `nextAction` and `children[]`. Correlate every row by UID and both generations. |
| Ready parent selected for destruction | Separate irreversible `spec.teardown` with `mode: Destroy`, `parentUID` and `renderDigest`. All children must qualify. | Track reverse order and confirmed effects. Ordinary DELETE retains suspended children. |
| Producer [IaCStack](../config/crd/iacstack.yaml) | Explicit public `spec.outputs` in a reviewed workflow | `status.outputPublication` and `status.outputContractV2`. Freshness and comparison have distinct meanings. |
| Consumer IaCStack | `spec.dependsOn[].checkOnOutputChange` with optional complete `checkOutputKeys`. Declare typed `spec.inputRefs` separately. | `status.dependencyImpactV2.items[]` and `partial`. Verify source UID and sequence, target UID and generation, assessment and check reference. |
| IaCStackCheckRequest | The controller delivers an eligible automatic Check with `spec.upstream` bound to the publication. | Read the exact UID, upstream version and digest, phase, reason, workflow UID and closure. A Check does not authorize Apply. |

For a trusted destination read the named `iacstack-capabilities` ConfigMap in the installation namespace. The `iacstack.io/capabilities/v1` record uses the string `"history":"disabled"`. No cumulative execution list is exposed through the stack or its parent. Native queries still require the original binding, permissions and retained objects.

## Development projections

Existing v1alpha1 resources keep the same operations. Read optional status.execution.reviewBinding and status.driftObservation using the [consumer compatibility rules](design/rfc-011-consumer-compatibility.md). Never infer a permission, duration or successful closure from an omitted projection. See the [offline kit](../examples/orchestration/v1/README.md).

## v0.9.2 candidate · new installations only

Use `iacstack.io/v1beta1` for all seven core resources and the optional [Composition CRD](../config/optional/iacstackcomposition.yaml). Beta is the preferred and only storage version. Alpha remains served. Review [installation and upgrade limits](adr/0043-beta-new-installations.md) before testing. This candidate is unpublished.

### Instalações novas

Na candidata 0.9.2, use `iacstack.io/v1beta1` para os sete recursos básicos e para Composition, que continua opcional. Use CLI, Controller e chart da mesma candidata. Instale a CRD opcional antes de habilitar Composition. A descoberta prefere beta e apenas beta armazena novas gravações. Alpha continua disponível. Confira `status.storedVersions` nas CRDs instaladas. O Helm não atualiza CRDs existentes automaticamente. Instalações anteriores precisam de avaliação própria de atualização e recuperação. Não apague as CRDs nem o histórico de versões. A 0.9.1 publicada continua inalterada.
